#!/usr/bin/env python3
"""Validate the opt-in Cartesian-KS primary-ray renderer candidate.

This validator executes an already frozen safe/precise Release renderer.  It
does not build a product and it does not promote the candidate to a scientific
source renderer.  Its scope is deliberately limited to the real per-pixel
dispatch, source-free horizon/escape terminal ledger, conserved-quantity
telemetry, signed-spin coverage, step-size stability, deterministic replay,
and fail-closed CLI admission.

Every accepted segment now either receives a fast Bernstein-sign no-event
proof or the bounded interval Hermite certificate, and every terminal state is
a fresh Killing-tensor-aware fractional DP5 evaluation.  The certificate is
for the represented binary32 cubic-Hermite position interpolant, not the
unknown continuum geodesic.  A successful run is therefore ``PASS-SCOPED``
and never a whole-renderer promotion.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_kerr_ks_primary_candidate_render")
PAIR_NAME = "renderer_product_pair_v1.json"
FROZEN_NAME = "renderer_product_manifest.json"
SUMS_NAME = "SHA256SUMS"

WIDTH = 24
HEIGHT = 16
PIXELS = WIDTH * HEIGHT
MAX_STEPS = 12000
RELATIVE_TOLERANCE = 1.0e-6
BASE_H = 0.02
SPINS = (-0.999, -0.9, -0.5, 0.0, 0.5, 0.9, 0.999)
SWEEP_SPINS = (-0.9, 0.9)
H_SWEEP = (0.04, 0.02, 0.01, 0.005)

COLLISION64 = struct.Struct("<IffI4f4f4f")
TERMINAL_NAMES = (
    "unset",
    "diskHit",
    "horizonCapture",
    "outerEscape",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)
PHYSICAL_TERMINALS = {2, 3}
FAILURE_TERMINALS = {0, 1, 4, 5, 6}

CANDIDATE_KERNELS = {
    "metalCollisionTraceKernelName":
        "renderBHKSCartesianPrimaryCandidateGlobal",
    "metalLiteTraceKernelName":
        "renderBHKSCartesianPrimaryCandidateLiteGlobal",
    "metalLinearTraceKernelName":
        "renderBHKSCartesianPrimaryCandidateLinearGlobal",
    "metalTraceExecutionKernelName":
        "renderBHKSCartesianPrimaryCandidateGlobal",
}
CANDIDATE_KERNEL_TOKEN = "KSCartesianPrimaryCandidate"
CANDIDATE_CHART = (
    "physical-outgoing-cartesian-KS-via-Tprime=-U,aprime=-a"
)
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
CANDIDATE_ENCODING_PREFIX = (
    "KSPrimaryCandidateTerminalV2:hit=0;terminalStatus=physical-terminal;"
)

# Declared independently of observed output.
EVENT_RADIUS_TOLERANCE_M = 2.0e-5
ESCAPE_RATIO_TOLERANCE = 1.0e-6
EMBEDDED_ERROR_LIMIT = 1.0 + 2.0e-6
QT_RELATIVE_SPREAD_LIMIT = 2.0e-6
QT_STATIC_METRIC_RELATIVE_RESIDUAL_LIMIT = 5.0e-6
CAP_ABSOLUTE_SLACK = 2.0e-7


class ValidationError(RuntimeError):
    """A product, artifact, or execution contract was malformed."""


def compensated_product_sum(a: float, b: float, c: float, d: float) -> float:
    first = a * b
    second = c * d
    try:
        first_error = math.fma(a, b, -first)
        second_error = math.fma(c, d, -second)
        total = first + second
        total_error = math.fma(1.0, first, second - total)
        return total + (first_error + second_error + total_error)
    except AttributeError:
        return first + second


def ks_initial_invariants(
    initial_x: list[float],
    initial_p: list[float],
    integration_spin: float,
) -> dict[str, float]:
    x, y, z = initial_x[1:]
    p_t, p_x, p_y, p_z = initial_p
    a2 = integration_spin * integration_spin
    b = x * x + y * y + z * z - a2
    discriminant = math.sqrt(max(b * b + 4.0 * a2 * z * z, 0.0))
    r2 = 0.5 * (b + discriminant)
    if not (r2 > 0.0):
        raise ValidationError("initial Cartesian KS radius is invalid")
    r = math.sqrt(r2)
    radial_azimuth_scale = r2 + a2
    denominator = r2 * r2 + a2 * z * z
    if not (radial_azimuth_scale > 0.0 and denominator > 0.0):
        raise ValidationError("initial Cartesian KS geometry is singular")
    f = 2.0 * r * r2 / denominator
    n = (
        (r * x + integration_spin * y) / radial_azimuth_scale,
        (r * y - integration_spin * x) / radial_azimuth_scale,
        z / r,
    )
    spatial_squared = p_x * p_x + p_y * p_y + p_z * p_z
    l_dot_p = -p_t + n[0] * p_x + n[1] * p_y + n[2] * p_z
    two_h = -p_t * p_t + spatial_squared - f * l_dot_p * l_dot_p
    h_scale = p_t * p_t + spatial_squared + abs(f * l_dot_p * l_dot_p)
    rho_squared = compensated_product_sum(x, x, y, y)
    sin2 = rho_squared / radial_azimuth_scale
    if not (sin2 > 0.0 and sin2 <= 1.0 + 16.0 * 2.220446049250313e-16):
        raise ValidationError("initial Cartesian KS polar conditioning failed")
    sin_theta = math.sqrt(sin2)
    xy_dot_p = compensated_product_sum(x, p_x, y, p_y)
    p_theta = z / (r * sin_theta) * xy_dot_p - r * sin_theta * p_z
    p_phi = compensated_product_sum(x, p_y, -y, p_x)
    azimuth_term = (
        p_phi / sin_theta + integration_spin * p_t * sin_theta
    )
    killing_tensor_k = p_theta * p_theta + azimuth_term * azimuth_term
    absolute_azimuth_bound = (
        abs(p_phi) / sin_theta
        + abs(integration_spin * p_t) * sin_theta
    )
    killing_tensor_scale = (
        p_theta * p_theta
        + absolute_azimuth_bound * absolute_azimuth_bound
        + sum(value * value for value in initial_p)
    )
    values = (
        r,
        two_h,
        h_scale,
        p_phi,
        p_theta,
        killing_tensor_k,
        killing_tensor_scale,
    )
    if not all(math.isfinite(value) for value in values):
        raise ValidationError("initial Cartesian KS invariant is non-finite")
    if not (h_scale > 0.0 and killing_tensor_scale > 0.0):
        raise ValidationError("initial invariant normalization is invalid")
    return {
        "radius": r,
        "twoH": two_h,
        "normalizedTwoH": abs(two_h) / h_scale,
        "pPhi": p_phi,
        "pTheta": p_theta,
        "killingTensorK": killing_tensor_k,
        "killingTensorScale": killing_tensor_scale,
    }


@dataclass(frozen=True)
class CommandResult:
    name: str
    command: list[str]
    log: Path
    returncode: int
    output: str
    started_utc: str
    ended_utc: str
    environment_overlay: dict[str, str]

    def report(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "cwd": str(ROOT),
            "environmentOverlay": self.environment_overlay,
            "startedUTC": self.started_utc,
            "endedUTC": self.ended_utc,
            "returnCode": self.returncode,
            "log": str(self.log),
            "logSHA256": sha256_file(self.log),
        }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--binary",
        type=Path,
        required=True,
        help=(
            "Blackhole executable inside a freeze_renderer_product.py "
            "Release directory"
        ),
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--timeout-seconds", type=float, default=600.0)
    return parser.parse_args()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValidationError(f"JSON root is not an object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def run_logged(
    name: str,
    command: list[str],
    log_dir: Path,
    *,
    timeout: float,
    environment_overlay: dict[str, str] | None = None,
) -> CommandResult:
    print("+", " ".join(command), flush=True)
    started = utc_now()
    environment = os.environ.copy()
    overlay = {"BH_TRACE_PIPELINES": "1", "LC_ALL": "C"}
    if environment_overlay:
        overlay.update(environment_overlay)
    environment.update(overlay)
    try:
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=environment,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
            timeout=timeout,
        )
        output = completed.stdout
        returncode = completed.returncode
    except subprocess.TimeoutExpired as error:
        partial = error.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        output = partial + f"\nvalidator timeout after {timeout:.1f} seconds\n"
        returncode = 124
    ended = utc_now()
    log = log_dir / f"{name}.log"
    log.write_text(output, encoding="utf-8")
    return CommandResult(
        name=name,
        command=command,
        log=log,
        returncode=returncode,
        output=output,
        started_utc=started,
        ended_utc=ended,
        environment_overlay=overlay,
    )


def source_aggregate(rows: list[dict[str, Any]]) -> str:
    aggregate = hashlib.sha256()
    for row in rows:
        aggregate.update(str(row["path"]).encode("utf-8"))
        aggregate.update(b"\0")
        aggregate.update(str(row["sha256"]).encode("ascii"))
        aggregate.update(b"\0")
        aggregate.update(str(int(row["bytes"])).encode("ascii"))
        aggregate.update(b"\n")
    return aggregate.hexdigest()


def parse_sha256sums(path: Path) -> dict[str, str]:
    rows: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if match is None or match.group(2) in rows:
            raise ValidationError(f"malformed frozen checksum row: {line!r}")
        rows[match.group(2)] = match.group(1)
    return rows


def product_provenance(
    binary_argument: Path,
    log_dir: Path,
    *,
    timeout: float,
) -> tuple[dict[str, Any], dict[str, bool], dict[str, dict[str, Any]]]:
    binary = binary_argument.expanduser().resolve()
    product_dir = binary.parent
    metallib = product_dir / "default.metallib"
    pair_path = product_dir / PAIR_NAME
    frozen_path = product_dir / FROZEN_NAME
    sums_path = product_dir / SUMS_NAME
    required = (binary, metallib, pair_path, frozen_path, sums_path)
    if binary.name != "Blackhole":
        raise ValidationError("--binary must name the frozen Blackhole executable")
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValidationError(f"frozen renderer is missing or not executable: {binary}")
    if not all(path.is_file() and path.stat().st_size > 0 for path in required[1:]):
        raise ValidationError(
            "frozen product must contain nonempty default.metallib, "
            f"{PAIR_NAME}, {FROZEN_NAME}, and {SUMS_NAME}"
        )

    pair = load_json(pair_path)
    frozen = load_json(frozen_path)
    sums = parse_sha256sums(sums_path)
    hashes = {
        "binary": sha256_file(binary),
        "metallib": sha256_file(metallib),
        "pairManifest": sha256_file(pair_path),
        "frozenManifest": sha256_file(frozen_path),
    }
    rows = frozen.get("sources", {}).get("files", [])
    if not isinstance(rows, list) or not rows:
        raise ValidationError("frozen manifest has no source ledger")
    normalized_rows: list[dict[str, Any]] = []
    previous = ""
    row_valid = True
    for item in rows:
        if not isinstance(item, dict):
            row_valid = False
            continue
        path = str(item.get("path", ""))
        digest = str(item.get("sha256", ""))
        try:
            size = int(item.get("bytes", -1))
        except (TypeError, ValueError):
            size = -1
        if (
            not path
            or path <= previous
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or size < 0
        ):
            row_valid = False
        normalized_rows.append({"path": path, "sha256": digest, "bytes": size})
        previous = path
    aggregate = source_aggregate(normalized_rows)
    source_paths = {row["path"] for row in normalized_rows}
    required_source_paths = {
        "Blackhole/Metal/gr_math.metal",
        "Blackhole/Metal/Compose/kernels.metalh",
        "Blackhole/Metal/volume_rt.metal",
        "Blackhole/Sources/Core/ABI/PackedParams.swift",
        "Blackhole/Sources/Params/ParamsBuilder.swift",
        "Blackhole/Sources/Params/ParamsBuilderAssets.swift",
        "Blackhole/Sources/Render/Core/MetalPipelines.swift",
        "Blackhole/Sources/Render/Core/RenderExecution.swift",
        "Blackhole/Sources/Render/Core/RenderResourcePolicy.swift",
        "Blackhole/Sources/Render/Core/RenderOutputs.swift",
        "Blackhole/Sources/Render/Core/RenderSetup.swift",
        "Blackhole/Sources/Render/Planning/RenderExecutionPlan.swift",
        "Blackhole/Sources/Render/Trace/RenderTracePhase.swift",
    }

    product = frozen.get("product", {})
    sources = frozen.get("sources", {})
    embedded_contract = product.get("buildContract", {})
    expected_sums = {
        "Blackhole": hashes["binary"],
        "default.metallib": hashes["metallib"],
        PAIR_NAME: hashes["pairManifest"],
        FROZEN_NAME: hashes["frozenManifest"],
    }

    abi_result = run_logged(
        "product_validate_packed_abi",
        [str(binary), "--validate-packed-abi"],
        log_dir,
        timeout=min(timeout, 60.0),
    )
    contract_result = run_logged(
        "product_print_build_contract",
        [str(binary), "--print-build-contract"],
        log_dir,
        timeout=min(timeout, 60.0),
    )
    executions = {
        "packedABI": abi_result.report(),
        "buildContract": contract_result.report(),
    }
    try:
        queried_contract = json.loads(contract_result.output)
    except json.JSONDecodeError:
        queried_contract = {}

    checks = {
        "frozen_manifest_schema_and_release":
            frozen.get("schema") == "blackhole-frozen-renderer-product-v1"
            and frozen.get("status") == "FROZEN"
            and frozen.get("configuration") == "Release",
        "frozen_sha256sums_exact":
            sums == expected_sums,
        "frozen_product_hashes_exact":
            product.get("binarySHA256") == hashes["binary"]
            and product.get("metallibSHA256") == hashes["metallib"]
            and product.get("pairManifestSHA256") == hashes["pairManifest"],
        "frozen_product_sizes_exact":
            int(product.get("binaryBytes", -1)) == binary.stat().st_size
            and int(product.get("metallibBytes", -1)) == metallib.stat().st_size
            and int(product.get("pairManifestBytes", -1)) == pair_path.stat().st_size,
        "source_ledger_well_formed_and_complete":
            row_valid
            and int(sources.get("count", -1)) == len(normalized_rows)
            and sources.get("aggregateSHA256") == aggregate
            and required_source_paths.issubset(source_paths),
        "pair_manifest_exact_product_binding":
            pair.get("schema") == "blackhole-renderer-product-pair-v1"
            and pair.get("executableFileName") == "Blackhole"
            and pair.get("executableSHA256") == hashes["binary"]
            and pair.get("metalLibraryFileName") == "default.metallib"
            and pair.get("metalLibrarySHA256") == hashes["metallib"]
            and pair.get("metalLibraryLoadPolicy") == "executable-adjacent-v1"
            and pair.get("productPairPolicy") == "adjacent-sha256-manifest-v1"
            and pair.get("metalMathMode") == "safe-precise",
        "pair_manifest_exact_source_binding":
            pair.get("sourceSelection") ==
                "renderer-product-pair-xcfilelist-v1"
            and int(pair.get("sourceFileCount", -1)) == len(normalized_rows)
            and pair.get("sourceAggregateSHA256") == aggregate,
        "embedded_build_contract_binding":
            isinstance(embedded_contract, dict)
            and embedded_contract.get("schema") ==
                "blackhole-renderer-build-contract-v3"
            and embedded_contract.get("packedABIValidated") is True
            and embedded_contract.get("executableSHA256") == hashes["binary"]
            and embedded_contract.get("metalLibrarySHA256") == hashes["metallib"]
            and embedded_contract.get("productPairManifestSHA256") ==
                hashes["pairManifest"]
            and embedded_contract.get("sourceAggregateSHA256") == aggregate
            and embedded_contract.get("metalMathMode") == "safe-precise",
        "live_packed_abi_validation":
            abi_result.returncode == 0
            and "PackedParams ABI validation passed" in abi_result.output,
        "live_build_contract_binding":
            contract_result.returncode == 0
            and isinstance(queried_contract, dict)
            and queried_contract.get("schema") ==
                "blackhole-renderer-build-contract-v3"
            and queried_contract.get("packedABIValidated") is True
            and queried_contract.get("executableSHA256") == hashes["binary"]
            and queried_contract.get("metalLibrarySHA256") == hashes["metallib"]
            and queried_contract.get("productPairManifestSHA256") ==
                hashes["pairManifest"]
            and queried_contract.get("sourceAggregateSHA256") == aggregate
            and queried_contract.get("metalMathMode") == "safe-precise",
    }

    workspace_matches = 0
    for row in normalized_rows:
        path = ROOT / row["path"]
        if (
            path.is_file()
            and path.stat().st_size == row["bytes"]
            and sha256_file(path) == row["sha256"]
        ):
            workspace_matches += 1

    return {
        "directory": str(product_dir),
        "binary": str(binary),
        "binaryBytes": binary.stat().st_size,
        "binarySHA256": hashes["binary"],
        "metallib": str(metallib),
        "metallibBytes": metallib.stat().st_size,
        "metallibSHA256": hashes["metallib"],
        "pairManifest": str(pair_path),
        "pairManifestSHA256": hashes["pairManifest"],
        "frozenManifest": str(frozen_path),
        "frozenManifestSHA256": hashes["frozenManifest"],
        "frozenProductID": frozen.get("productID"),
        "sourceSelection": sources.get("selection"),
        "sourceFileCount": len(normalized_rows),
        "sourceAggregateSHA256": aggregate,
        "workspaceSourceMatchesFrozenCount": workspace_matches,
        "workspaceSourceMatchIsInformational": True,
    }, checks, executions


def spin_label(value: float) -> str:
    sign = "m" if value < 0.0 else "p"
    digits = f"{abs(value):.3f}".rstrip("0").rstrip(".").replace(".", "p")
    return f"{sign}{digits}"


def h_label(value: float) -> str:
    return f"{value:.3f}".rstrip("0").rstrip(".").replace(".", "p")


def replace_option(command: list[str], option: str, value: str) -> list[str]:
    result = list(command)
    index = result.index(option)
    if index + 1 >= len(result):
        raise ValidationError(f"option has no value: {option}")
    result[index + 1] = value
    return result


def candidate_command(
    binary: Path,
    *,
    spin: float,
    h: float,
    output: Path,
    collisions: Path,
    integrator: str | None = "cartesian-ks-candidate",
) -> list[str]:
    command = [
        str(binary),
        "--width", str(WIDTH),
        "--height", str(HEIGHT),
        "--preset", "fast",
        "--metric", "kerr",
        "--spin", f"{spin:.17g}",
        "--camX", "10",
        "--camY", "0",
        "--camZ", "3",
        "--fov", "45",
        "--observer-frame", "static",
        "--disk-mode", "thin",
        "--disk-model", "flow",
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--realism-profile", "physical",
        "--background", "off",
        "--maxSteps", str(MAX_STEPS),
        "--h", f"{h:.17g}",
        "--kerr-tol", f"{RELATIVE_TOLERANCE:.17g}",
        "--teff-model", "nt",
        "--trace-hdr-direct", "off",
        "--realism-debug", "ray-terminal-diagnostics",
        "--debug",
        "--collisions-out", str(collisions),
        "--output", str(output),
    ]
    if integrator is not None:
        insert_at = command.index("--camX")
        command[insert_at:insert_at] = [
            "--geodesic-integrator", integrator,
        ]
    return command


def decode_collision64(
    path: Path,
    metadata: dict[str, Any],
    *,
    spin: float,
) -> dict[str, Any]:
    stride = int(metadata.get("collisionStride", -1))
    payload = path.read_bytes()
    if stride != COLLISION64.size or len(payload) != PIXELS * COLLISION64.size:
        raise ValidationError(
            f"{path}: expected {PIXELS} CollisionInfo64 records, "
            f"got stride={stride}, bytes={len(payload)}"
        )
    packed_spin = float(metadata.get("observerSpinScale", math.nan))

    rows: list[dict[str, Any]] = []
    statuses = bytearray()
    for index in range(PIXELS):
        values = COLLISION64.unpack_from(payload, index * COLLISION64.size)
        row = {
            "index": index,
            "x": index % WIDTH,
            "y": index // WIDTH,
            "hit": int(values[0]),
            "finalRadiusM": float(values[1]),
            "maxNormalizedHamiltonian": float(values[2]),
            "terminalStatus": int(values[3]),
            "initialX": [float(value) for value in values[4:8]],
            "initialP": [float(value) for value in values[8:12]],
            "maxNormalizedKillingDrift": float(values[12]),
            "maxNormalizedKillingTensorDrift": float(values[13]),
            "maxEmbeddedError": float(values[14]),
            "affineSpanM": float(values[15]),
        }
        row["physicalQT"] = -row["initialP"][0]
        row["initialInvariants"] = ks_initial_invariants(
            row["initialX"], row["initialP"], -packed_spin
        )
        rows.append(row)
        status = row["terminalStatus"]
        statuses.append(status if 0 <= status <= 255 else 255)

    counts = {
        name: sum(row["terminalStatus"] == index for row in rows)
        for index, name in enumerate(TERMINAL_NAMES)
    }
    finite_fields = (
        "finalRadiusM",
        "maxNormalizedHamiltonian",
        "maxEmbeddedError",
        "physicalQT",
        "maxNormalizedKillingDrift",
        "maxNormalizedKillingTensorDrift",
        "affineSpanM",
    )
    finite = all(
        all(math.isfinite(float(row[field])) for field in finite_fields)
        and all(math.isfinite(value) for value in row["initialX"])
        and all(math.isfinite(value) for value in row["initialP"])
        for row in rows
    )
    horizon = 1.0 + math.sqrt(
        max(0.0, 1.0 - packed_spin * packed_spin)
    )
    horizon_rows = [
        row for row in rows if row["terminalStatus"] == 2
    ]
    escape_rows = [
        row for row in rows if row["terminalStatus"] == 3
    ]
    observer_event = metadata.get("observerEventBL", [])
    observer_radius_m = (
        float(observer_event[1])
        if isinstance(observer_event, list) and len(observer_event) == 4
        else math.nan
    )
    disk_outer_radius_m = 2.0 * float(
        metadata.get("rcp", math.nan)
    )
    escape_multiplier = max(
        float(metadata.get("kerrEscapeMult", math.nan)), 1.0
    )
    source_outer_m = max(disk_outer_radius_m, 2.0)
    # Mirrors trace_outer_escape_radius_for_observer_m: the multiplier is
    # capped at re + max(2 rs, re/2).
    expected_escape_radius_m = max(
        min(escape_multiplier * source_outer_m,
            source_outer_m + max(4.0, 0.5 * source_outer_m)),
        observer_radius_m + max(4.0, 0.125 * observer_radius_m),
    )
    q_t = [row["physicalQT"] for row in rows]
    q_t_scale = max(abs(sum(q_t) / len(q_t)), 1.0e-30)
    observer_theta = (
        float(observer_event[2])
        if isinstance(observer_event, list) and len(observer_event) == 4
        else math.nan
    )
    sigma = (
        observer_radius_m * observer_radius_m
        + packed_spin * packed_spin * math.cos(observer_theta) ** 2
    )
    expected_static_q_t = math.sqrt(
        max(0.0, 1.0 - 2.0 * observer_radius_m / sigma)
    )
    max_static_q_t_relative_residual = max(
        (
            abs(value - expected_static_q_t)
            / max(abs(expected_static_q_t), 1.0e-30)
            for value in q_t
        ),
        default=math.inf,
    )
    max_horizon_residual = max(
        (abs(row["finalRadiusM"] - horizon) for row in horizon_rows),
        default=math.inf,
    )
    max_escape_event_residual = max(
        (
            abs(row["finalRadiusM"] - expected_escape_radius_m)
            for row in escape_rows
        ),
        default=math.inf,
    )
    maximum_h = max(
        (row["maxNormalizedHamiltonian"] for row in rows),
        default=math.inf,
    )
    maximum_killing = max(
        (row["maxNormalizedKillingDrift"] for row in rows),
        default=math.inf,
    )
    maximum_killing_tensor = max(
        (row["maxNormalizedKillingTensorDrift"] for row in rows),
        default=math.inf,
    )
    maximum_embedded = max(
        (row["maxEmbeddedError"] for row in rows),
        default=math.inf,
    )
    q_t_relative_spread = (
        (max(q_t) - min(q_t)) / q_t_scale if q_t else math.inf
    )
    maximum_initial_h = max(
        (
            row["initialInvariants"]["normalizedTwoH"]
            for row in rows
        ),
        default=math.inf,
    )
    maximum_initial_radius_residual = max(
        (
            abs(row["initialInvariants"]["radius"] - observer_radius_m)
            for row in rows
        ),
        default=math.inf,
    )
    initial_x_exactly_shared = (
        bool(rows)
        and all(
            struct.pack("<4f", *row["initialX"])
            == struct.pack("<4f", *rows[0]["initialX"])
            for row in rows
        )
    )
    distinct_initial_p = len(
        {struct.pack("<4f", *row["initialP"]) for row in rows}
    )
    payload_semantics = (
        finite
        and all(row["hit"] == 0 for row in rows)
        and all(row["terminalStatus"] in PHYSICAL_TERMINALS for row in rows)
        and all(row["maxEmbeddedError"] >= 0.0 for row in rows)
        and all(row["maxNormalizedHamiltonian"] >= 0.0 for row in rows)
        and all(row["maxNormalizedKillingDrift"] >= 0.0 for row in rows)
        and all(
            row["maxNormalizedKillingTensorDrift"] >= 0.0
            for row in rows
        )
        and all(row["physicalQT"] > 0.0 for row in rows)
        and all(row["affineSpanM"] > 0.0 for row in rows)
        and initial_x_exactly_shared
        and distinct_initial_p > 1
        and bool(horizon_rows)
        and bool(escape_rows)
    )
    return {
        "path": str(path),
        "bytes": len(payload),
        "sha256": sha256_bytes(payload),
        "statusMapSHA256": sha256_bytes(bytes(statuses)),
        "statusBytesHex": bytes(statuses).hex(),
        "counts": counts,
        "hitCount": sum(row["hit"] != 0 for row in rows),
        "physicalTerminalCount": sum(
            row["terminalStatus"] in PHYSICAL_TERMINALS for row in rows
        ),
        "failureTerminalCount": sum(
            row["terminalStatus"] in FAILURE_TERMINALS for row in rows
        ),
        "horizonRadiusM": horizon,
        "escapeRadiusMFromIndependentMetadataFormula":
            expected_escape_radius_m,
        "maxHorizonEventResidualM": max_horizon_residual,
        "maxEscapeEventResidualM": max_escape_event_residual,
        "maxNormalizedHamiltonian": maximum_h,
        "maxNormalizedKillingDrift": maximum_killing,
        "maxNormalizedKillingTensorDrift": maximum_killing_tensor,
        "maxEmbeddedError": maximum_embedded,
        "maxInitialNormalizedHamiltonian": maximum_initial_h,
        "maxInitialObserverRadiusResidualM":
            maximum_initial_radius_residual,
        "initialXBitIdenticalAcrossPinholePixels":
            initial_x_exactly_shared,
        "distinctInitialCanonicalMomenta": distinct_initial_p,
        "physicalQTMinimum": min(q_t) if q_t else math.nan,
        "physicalQTMaximum": max(q_t) if q_t else math.nan,
        "physicalQTRelativeSpread": q_t_relative_spread,
        "physicalQTExpectedFromStaticMetric": expected_static_q_t,
        "physicalQTMaxRelativeResidualAgainstStaticMetric":
            max_static_q_t_relative_residual,
        "affineSpanMRange": [
            min((row["affineSpanM"] for row in rows), default=math.nan),
            max((row["affineSpanM"] for row in rows), default=math.nan),
        ],
        "finite": finite,
        "payloadSemanticsValid": payload_semantics,
    }


def candidate_metadata_checks(
    metadata: dict[str, Any],
    product: dict[str, Any],
    collision: dict[str, Any],
    *,
    spin: float,
    h: float,
) -> dict[str, bool]:
    counts = metadata.get("rayTerminalCounts", {})
    metadata_counts = {
        name: int(counts.get(name, -1))
        for name in TERMINAL_NAMES
    } if isinstance(counts, dict) else {}
    h_cap = float(metadata.get("ksPrimaryCandidateHamiltonianCap", math.nan))
    killing_cap = float(metadata.get("ksPrimaryCandidateKillingCap", math.nan))
    kernel_checks = all(
        metadata.get(key) == expected
        for key, expected in CANDIDATE_KERNELS.items()
    )
    checks = {
        "metadata_product_binding":
            metadata.get("metalMathMode") == "safe-precise"
            and metadata.get("metalLibrarySHA256") ==
                product["metallibSHA256"]
            and metadata.get("productPairPolicy") ==
                "adjacent-sha256-manifest-v1"
            and metadata.get("productPairManifestSHA256") ==
                product["pairManifestSHA256"]
            and int(metadata.get("rendererSourceFileCount", -1)) ==
                int(product["sourceFileCount"])
            and metadata.get("rendererSourceAggregateSHA256") ==
                product["sourceAggregateSHA256"],
        "metadata_fixture_binding":
            int(metadata.get("width", -1)) == WIDTH
            and int(metadata.get("height", -1)) == HEIGHT
            and math.isclose(
                float(metadata.get("spin", math.nan)),
                spin,
                rel_tol=0.0,
                abs_tol=2.0e-7,
            )
            and math.isclose(
                float(metadata.get("h", math.nan)),
                h,
                rel_tol=2.0e-7,
                abs_tol=1.0e-9,
            )
            and int(metadata.get("maxSteps", -1)) == MAX_STEPS
            and int(metadata.get("collisionStride", -1)) == 64,
        "candidate_schema_and_policy":
            metadata.get("geodesicIntegrator") ==
                "cartesian-ks-candidate"
            and metadata.get("ksPrimaryCandidateEnabled") is True
            and metadata.get("ksPrimaryCandidateCoordinateChart") ==
                CANDIDATE_CHART
            and metadata.get("ksPrimaryCandidateDiagnosticSchema") ==
                "KSPrimaryCandidateTerminalV2"
            and metadata.get(
                "ksPrimaryCandidateExactInitialCanonicalStateReadback"
            ) is True
            and math.isclose(
                float(metadata.get(
                    "ksPrimaryCandidateEffectiveRelativeTolerance",
                    math.nan,
                )),
                RELATIVE_TOLERANCE,
                rel_tol=0.0,
                abs_tol=1.0e-12,
            )
            and metadata.get("ksPrimaryCandidateEventPolicy") ==
                CANDIDATE_EVENT_POLICY
            and metadata.get(
                "ksPrimaryCandidateScientificPromotionAllowed"
            ) is False
            and str(metadata.get("kerrTerminalInvariantEncoding", "")).startswith(
                CANDIDATE_ENCODING_PREFIX
            ),
        "candidate_observer_and_capture_metadata_exact":
            metadata.get("observerFrameRequested") == "static"
            and metadata.get("observerFrameResolved") == "static"
            and metadata.get("rayCanonicalNormalization") ==
                (
                    "outgoing-KS-past-directed-q=-u+sum_i(n^i*e_i)-"
                    "with-p.u_obs=1-v1"
                )
            and metadata.get("observerRayDiagnosticEncoding") ==
                "not-applicable-use-KSPrimaryCandidateTerminalV2"
            and str(metadata.get(
                "rayTerminalInvalidStateSemantics", ""
            )).startswith("KSPrimaryCandidateTerminalV2_")
            and float(metadata.get(
                "kerrHorizonPaddingEpsilon", math.nan
            )) == 0.0
            and float(metadata.get(
                "kerrCaptureExcisionProductionDefaultFactor", math.nan
            )) == 0.0
            and metadata.get("kerrCaptureExcisionProductionPolicy") ==
                (
                    "exact-r_plus-outgoing-KS-radial-event-with-declared-"
                    "root-residual;no-BL-excision"
                ),
        "candidate_kernels_exact": kernel_checks,
        "function_constant_metric_is_kerr_across_signed_spin_limit":
            int(metadata.get("metalFunctionConstantMetric", -1)) == 1,
        "source_and_radiance_metadata_are_explicitly_not_applicable":
            metadata.get("spectralEncoding") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("gFactorEncoding") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("collisionTemperatureEncoding") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("collisionTemperatureModel") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("emissionAngleEncoding") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("emissionAngleRoundoffEncoding") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("thinSurfaceGeometry") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("diskModel") ==
                "none-source-free-terminal-diagnostic-v1"
            and metadata.get("bridgeCoordinateFrame") ==
                "not-applicable-source-free-terminal-diagnostic"
            and metadata.get("bridgeFields") == []
            and metadata.get("intrinsicSourceContract") ==
                "none-source-free-terminal-diagnostic-v1"
            and metadata.get("proceduralDiskTurbulenceEnabled") is False
            and metadata.get("proceduralPrecisionTextureEnabled") is False
            and metadata.get("proceduralCloudEnabled") is False
            and metadata.get("proceduralPCDEnabled") is False
            and metadata.get("phenomenologicalAtlasHotSkinEnabled") is False,
        "candidate_numerical_contract_is_explicit":
            math.isclose(
                float(metadata.get(
                    "ksPrimaryCandidateEventRadiusToleranceM", math.nan
                )),
                2.0e-5,
                rel_tol=0.0,
                abs_tol=1.0e-12,
            )
            and int(metadata.get(
                "ksPrimaryCandidateEventScanIntervals", -1
            )) == 0
            and int(metadata.get(
                "ksPrimaryCandidateEventBisectionIterations", -1
            )) == 0
            and metadata.get(
                "ksPrimaryCandidateEventCertificateScope"
            ) == CANDIDATE_CERTIFICATE_SCOPE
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
            and math.isclose(
                float(metadata.get(
                    "ksPrimaryCandidateMinimumStepM", math.nan
                )),
                max(min(h * 0.0001, 1.0e-5), 1.0e-7),
                rel_tol=2.0e-7,
                abs_tol=1.0e-12,
            )
            and math.isclose(
                float(metadata.get(
                    "ksPrimaryCandidateMaximumStepM", math.nan
                )),
                max(h * 8.0, max(min(h * 0.0001, 1.0e-5), 1.0e-7)),
                rel_tol=2.0e-7,
                abs_tol=1.0e-9,
            )
            and int(metadata.get(
                "ksPrimaryCandidateTargetAcceptedStepLimit", -1
            )) == 40000
            and int(metadata.get(
                "ksPrimaryCandidateAttemptBudget", -1
            )) == 480000
            and str(metadata.get(
                "ksPrimaryCandidateKillingDriftNormalization", ""
            )).startswith("abs(delta-pT-or-delta-")
            and str(metadata.get(
                "ksPrimaryCandidateKillingTensorDriftNormalization", ""
            )).startswith("abs(K-K0)/")
            and str(metadata.get(
                "ksPrimaryCandidateFailureDiagnosticEncoding", ""
            )).startswith("failure:noise=stage"),
        "terminal_ledger_exact":
            metadata_counts == collision["counts"]
            and int(metadata.get("rayTerminalExpectedRays", -1)) == PIXELS
            and int(metadata.get("rayTerminalConsistencyFailures", -1)) == 0
            and metadata.get("rayTerminalLedgerComplete") is True
            and metadata.get("rayTerminalDiagnosticExemption") ==
                "ray-terminal-debug-only"
            and metadata.get("rayTerminalAccountingScope") ==
                "collision64-host-scan-one-primary-ray-per-pixel-v1",
        "source_free_physical_terminals_only":
            collision["hitCount"] == 0
            and collision["physicalTerminalCount"] == PIXELS
            and collision["failureTerminalCount"] == 0
            and collision["counts"]["diskHit"] == 0
            and collision["counts"]["horizonCapture"] > 0
            and collision["counts"]["outerEscape"] > 0
            and collision["payloadSemanticsValid"],
        "hamiltonian_cap_declared_and_met":
            math.isfinite(h_cap)
            and h_cap > 0.0
            and math.isclose(h_cap, 2.0e-4, rel_tol=0.0, abs_tol=1.0e-12)
            and collision["maxNormalizedHamiltonian"] <=
                h_cap + CAP_ABSOLUTE_SLACK,
        "killing_cap_declared_and_met":
            math.isfinite(killing_cap)
            and killing_cap > 0.0
            and math.isclose(
                killing_cap, 2.0e-4, rel_tol=0.0, abs_tol=1.0e-12
            )
            and collision["maxNormalizedKillingDrift"] <=
                killing_cap + CAP_ABSOLUTE_SLACK,
        "killing_tensor_cap_declared_and_met":
            math.isfinite(float(metadata.get(
                "ksPrimaryCandidateKillingTensorCap", math.nan
            )))
            and math.isclose(
                float(metadata.get(
                    "ksPrimaryCandidateKillingTensorCap", math.nan
                )),
                2.0e-4,
                rel_tol=0.0,
                abs_tol=1.0e-12,
            )
            and collision["maxNormalizedKillingTensorDrift"] <=
                float(metadata["ksPrimaryCandidateKillingTensorCap"])
                + CAP_ABSOLUTE_SLACK,
        "embedded_error_accepted_segment_cap":
            collision["maxEmbeddedError"] <= EMBEDDED_ERROR_LIMIT,
        "event_residuals_within_declared_gate":
            collision["maxHorizonEventResidualM"] <=
                EVENT_RADIUS_TOLERANCE_M
            and collision["maxEscapeEventResidualM"] <=
                EVENT_RADIUS_TOLERANCE_M,
        "exact_initial_canonical_state_payload_is_valid":
            collision["initialXBitIdenticalAcrossPinholePixels"]
            and collision["distinctInitialCanonicalMomenta"] > 1
            and collision["maxInitialObserverRadiusResidualM"] <=
                EVENT_RADIUS_TOLERANCE_M
            and collision["maxInitialNormalizedHamiltonian"] <=
                h_cap + CAP_ABSOLUTE_SLACK,
        "physical_qt_finite_positive_and_static_observer_constant":
            collision["physicalQTMinimum"] > 0.0
            and math.isfinite(collision["physicalQTMaximum"])
            and collision["physicalQTRelativeSpread"] <=
                QT_RELATIVE_SPREAD_LIMIT
            and collision[
                "physicalQTMaxRelativeResidualAgainstStaticMetric"
            ] <= QT_STATIC_METRIC_RELATIVE_RESIDUAL_LIMIT,
    }
    return checks


def run_candidate_case(
    name: str,
    binary: Path,
    product: dict[str, Any],
    run_dir: Path,
    log_dir: Path,
    *,
    spin: float,
    h: float,
    timeout: float,
) -> dict[str, Any]:
    case_dir = run_dir / name
    case_dir.mkdir()
    image = case_dir / "frame.png"
    collisions = case_dir / "frame.collisions.bin"
    command = candidate_command(
        binary,
        spin=spin,
        h=h,
        output=image,
        collisions=collisions,
    )
    result = run_logged(name, command, log_dir, timeout=timeout)
    metadata_path = Path(str(collisions) + ".json")
    case: dict[str, Any] = {
        "spin": spin,
        "h": h,
        "execution": result.report(),
        "image": str(image),
        "collisions": str(collisions),
        "metadata": str(metadata_path),
        "checks": {},
    }
    try:
        if result.returncode != 0:
            raise ValidationError(f"renderer exited {result.returncode}")
        if not image.is_file() or not collisions.is_file() or not metadata_path.is_file():
            raise ValidationError("renderer did not publish image/collision/metadata triplet")
        metadata = load_json(metadata_path)
        decoded = decode_collision64(collisions, metadata, spin=spin)
        checks = candidate_metadata_checks(
            metadata, product, decoded, spin=spin, h=h
        )
        checks["selected_candidate_kernels_recorded_in_log"] = all(
            expected in result.output
            for expected in CANDIDATE_KERNELS.values()
            if expected != CANDIDATE_KERNELS["metalLiteTraceKernelName"]
        )
        # The full collision route need not instantiate the lite pipeline on
        # every host implementation; metadata remains authoritative for it.
        case.update({
            "imageBytes": image.stat().st_size,
            "imageSHA256": sha256_file(image),
            "collision": decoded,
            "metadataBytes": metadata_path.stat().st_size,
            "metadataSHA256": sha256_file(metadata_path),
            "metadataSummary": {
                key: metadata.get(key)
                for key in (
                    "version",
                    "metalMathMode",
                    "metalLibrarySHA256",
                    "productPairManifestSHA256",
                    "rendererSourceFileCount",
                    "rendererSourceAggregateSHA256",
                    "metalCollisionTraceKernelName",
                    "metalLiteTraceKernelName",
                    "metalLinearTraceKernelName",
                    "metalTraceExecutionKernelName",
                    "geodesicIntegrator",
                    "ksPrimaryCandidateEnabled",
                    "ksPrimaryCandidateCoordinateChart",
                    "ksPrimaryCandidateDiagnosticSchema",
                    "ksPrimaryCandidateEffectiveRelativeTolerance",
                    "ksPrimaryCandidateHamiltonianCap",
                    "ksPrimaryCandidateKillingCap",
                    "ksPrimaryCandidateEventRadiusToleranceM",
                    "ksPrimaryCandidateEventScanIntervals",
                    "ksPrimaryCandidateEventBisectionIterations",
                    "ksPrimaryCandidateEventCertificateScope",
                    "ksPrimaryCandidateEventCertificateEnabledMask",
                    "ksPrimaryCandidateEventCertificateFastNoEventProof",
                    "ksPrimaryCandidateEventCertificateFallback",
                    "ksPrimaryCandidateEventCertificateConstantStorage",
                    "ksPrimaryCandidateEventCertificateTargetDepth",
                    "ksPrimaryCandidateEventCertificateMaximumDepth",
                    "ksPrimaryCandidateEventCertificateNodeBudget",
                    "ksPrimaryCandidateEventCertificateStackBudget",
                    "ksPrimaryCandidateEventDirectRefinementIterations",
                    "ksPrimaryCandidateMinimumStepM",
                    "ksPrimaryCandidateMaximumStepM",
                    "ksPrimaryCandidateTargetAcceptedStepLimit",
                    "ksPrimaryCandidateAttemptBudget",
                    "ksPrimaryCandidateKillingDriftNormalization",
                    "ksPrimaryCandidateFailureDiagnosticEncoding",
                    "ksPrimaryCandidateEventPolicy",
                    "ksPrimaryCandidateScientificPromotionAllowed",
                    "spectralEncoding",
                    "gFactorEncoding",
                    "collisionTemperatureEncoding",
                    "collisionTemperatureModel",
                    "thinSurfaceGeometry",
                    "diskModel",
                    "bridgeCoordinateFrame",
                    "bridgeFields",
                    "intrinsicSourceContract",
                    "proceduralDiskTurbulenceEnabled",
                    "rayTerminalCounts",
                    "rayTerminalExpectedRays",
                    "rayTerminalConsistencyFailures",
                    "rayTerminalLedgerComplete",
                    "rayTerminalDiagnosticExemption",
                    "rayTerminalAccountingScope",
                )
            },
            "checks": checks,
        })
    except (OSError, ValueError, KeyError, ValidationError) as error:
        case["error"] = str(error)
        case["checks"] = {"artifact_audit_completed": False}
    case["passed"] = bool(case["checks"]) and all(case["checks"].values())
    return case


def run_legacy_case(
    name: str,
    binary: Path,
    run_dir: Path,
    log_dir: Path,
    *,
    explicit: bool,
    timeout: float,
) -> dict[str, Any]:
    case_dir = run_dir / name
    case_dir.mkdir()
    image = case_dir / "frame.png"
    collisions = case_dir / "frame.collisions.bin"
    command = candidate_command(
        binary,
        spin=0.9,
        h=BASE_H,
        output=image,
        collisions=collisions,
        integrator="legacy" if explicit else None,
    )
    result = run_logged(name, command, log_dir, timeout=timeout)
    metadata_path = Path(str(collisions) + ".json")
    case: dict[str, Any] = {
        "explicitLegacy": explicit,
        "execution": result.report(),
        "image": str(image),
        "collisions": str(collisions),
        "metadata": str(metadata_path),
    }
    try:
        if result.returncode != 0:
            raise ValidationError(f"legacy renderer exited {result.returncode}")
        if not image.is_file() or not collisions.is_file() or not metadata_path.is_file():
            raise ValidationError("legacy renderer did not publish all artifacts")
        metadata = load_json(metadata_path)
        kernel_values = [
            str(metadata.get(key, ""))
            for key in CANDIDATE_KERNELS
        ]
        checks = {
            "legacy_mode_recorded":
                metadata.get("geodesicIntegrator") == "legacy"
                and metadata.get("ksPrimaryCandidateEnabled") is False,
            "candidate_kernels_not_selected":
                all(CANDIDATE_KERNEL_TOKEN not in value for value in kernel_values)
                and CANDIDATE_KERNEL_TOKEN not in result.output,
            "collision64_shape":
                int(metadata.get("collisionStride", -1)) == 64
                and collisions.stat().st_size == PIXELS * 64,
        }
        case.update({
            "imageSHA256": sha256_file(image),
            "collisionSHA256": sha256_file(collisions),
            "metadataSHA256": sha256_file(metadata_path),
            "selectedKernels": {
                key: metadata.get(key) for key in CANDIDATE_KERNELS
            },
            "checks": checks,
            "passed": all(checks.values()),
        })
    except (OSError, ValueError, ValidationError) as error:
        case.update({
            "error": str(error),
            "checks": {"artifact_audit_completed": False},
            "passed": False,
        })
    return case


def run_negative_case(
    name: str,
    command: list[str],
    expected_fragment: str,
    output: Path,
    collisions: Path,
    log_dir: Path,
    *,
    timeout: float,
    environment_overlay: dict[str, str] | None = None,
) -> dict[str, Any]:
    result = run_logged(
        name,
        command,
        log_dir,
        timeout=timeout,
        environment_overlay=environment_overlay,
    )
    paths = (
        output,
        Path(str(output) + ".physics.json"),
        collisions,
        Path(str(collisions) + ".json"),
    )
    checks = {
        "rejected_before_render": result.returncode != 0,
        "expected_admission_message": expected_fragment in result.output,
        "no_artifact_published": not any(path.exists() for path in paths),
    }
    return {
        "execution": result.report(),
        "expectedMessageFragment": expected_fragment,
        "checks": checks,
        "passed": all(checks.values()),
    }


def status_map(case: dict[str, Any]) -> bytes:
    return bytes.fromhex(str(case["collision"]["statusBytesHex"]))


def all_values(mapping: dict[str, bool]) -> bool:
    return bool(mapping) and all(value is True for value in mapping.values())


def main() -> int:
    args = parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    run_dir = args.out_dir / "runs" / f"{stamp}-{os.getpid()}"
    log_dir = run_dir / "logs"
    log_dir.mkdir(parents=True)
    report_path = args.out_dir / "kerr_ks_primary_candidate_render_report.json"

    report: dict[str, Any] = {
        "schema": "blackhole-kerr-ks-primary-candidate-render-validation-v2",
        "status": "FAIL-PROMOTION",
        "promotionAllowed": False,
        "scope": (
            "Actual frozen Release per-pixel Cartesian-KS source-free "
            "horizon/escape candidate only"
        ),
        "startedUTC": utc_now(),
        "runDirectory": str(run_dir),
        "fixture": {
            "width": WIDTH,
            "height": HEIGHT,
            "pixels": PIXELS,
            "maxSteps": MAX_STEPS,
            "relativeTolerance": RELATIVE_TOLERANCE,
            "signedSpinGrid": list(SPINS),
            "stepSweepSpins": list(SWEEP_SPINS),
            "stepSweep": list(H_SWEEP),
        },
        "thresholds": {
            "hamiltonianCapExpected": 2.0e-4,
            "killingCapExpected": 2.0e-4,
            "killingTensorCapExpected": 2.0e-4,
            "capAbsoluteSlack": CAP_ABSOLUTE_SLACK,
            "acceptedEmbeddedErrorMaximum": EMBEDDED_ERROR_LIMIT,
            "horizonEventRadiusResidualMMaximum":
                EVENT_RADIUS_TOLERANCE_M,
            "escapeEventRadiusResidualMMaximum":
                EVENT_RADIUS_TOLERANCE_M,
            "physicalQTRelativeSpreadMaximum":
                QT_RELATIVE_SPREAD_LIMIT,
            "physicalQTStaticMetricRelativeResidualMaximum":
                QT_STATIC_METRIC_RELATIVE_RESIDUAL_LIMIT,
        },
        "checks": {},
        "failures": [],
        "caveats": [
            (
                "The candidate is source-free: it validates no disk hit, "
                "emissivity, absorption, radiative transfer, or camera sensor."
            ),
            (
                "The interval certificate proves earliest horizon/escape "
                "roots of each represented binary32 cubic-Hermite position "
                "interpolant, not the exact continuum geodesic."
            ),
            (
                "The observer is a single exterior BL ObserverStateV1 event "
                "adapted once into outgoing Cartesian Kerr-Schild coordinates."
            ),
            (
                "PASS-SCOPED is terminal/invariant evidence only and never a "
                "whole-renderer scientific-promotion claim."
            ),
        ],
    }

    try:
        product, product_checks, product_executions = product_provenance(
            args.binary,
            log_dir,
            timeout=args.timeout_seconds,
        )
        report["product"] = product
        report["productExecutions"] = product_executions
        report["productChecks"] = product_checks
        report["checks"]["frozen_release_product_bound"] = all_values(
            product_checks
        )
        binary = Path(product["binary"])

        if not report["checks"]["frozen_release_product_bound"]:
            raise ValidationError(
                "frozen Release product provenance did not validate"
            )

        cases: dict[str, dict[str, Any]] = {}
        for spin in SPINS:
            name = f"spin_{spin_label(spin)}_h_{h_label(BASE_H)}"
            cases[name] = run_candidate_case(
                name,
                binary,
                product,
                run_dir,
                log_dir,
                spin=spin,
                h=BASE_H,
                timeout=args.timeout_seconds,
            )
        for spin in SWEEP_SPINS:
            for h in H_SWEEP:
                name = f"spin_{spin_label(spin)}_h_{h_label(h)}"
                if name in cases:
                    continue
                cases[name] = run_candidate_case(
                    name,
                    binary,
                    product,
                    run_dir,
                    log_dir,
                    spin=spin,
                    h=h,
                    timeout=args.timeout_seconds,
                )
        report["candidateCases"] = cases
        report["checks"]["signed_spin_and_h_sweep_cases_pass"] = (
            len(cases) == len(SPINS) + len(SWEEP_SPINS) * (len(H_SWEEP) - 1)
            and all(case.get("passed") is True for case in cases.values())
        )

        sweep_comparisons: dict[str, Any] = {}
        sweep_stable = True
        for spin in SWEEP_SPINS:
            members = [
                cases[f"spin_{spin_label(spin)}_h_{h_label(h)}"]
                for h in H_SWEEP
            ]
            if not all(member.get("passed") is True for member in members):
                sweep_stable = False
                sweep_comparisons[spin_label(spin)] = {
                    "comparable": False,
                    "reason": "one or more sweep cases failed",
                }
                continue
            reference = status_map(members[-1])
            mismatches = {
                h_label(h): sum(
                    left != right
                    for left, right in zip(status_map(member), reference)
                )
                for h, member in zip(H_SWEEP, members)
            }
            exact = all(value == 0 for value in mismatches.values())
            sweep_stable = sweep_stable and exact
            sweep_comparisons[spin_label(spin)] = {
                "referenceH": H_SWEEP[-1],
                "statusMismatchPixelsAgainstFinest": mismatches,
                "terminalMapExactAcrossSweep": exact,
            }
        report["stepSweepComparisons"] = sweep_comparisons
        report["checks"]["terminal_maps_exact_across_h_sweeps"] = sweep_stable

        repeat_name = "spin_p0p9_h_0p02_exact_repeat"
        repeat = run_candidate_case(
            repeat_name,
            binary,
            product,
            run_dir,
            log_dir,
            spin=0.9,
            h=BASE_H,
            timeout=args.timeout_seconds,
        )
        reference = cases[
            f"spin_{spin_label(0.9)}_h_{h_label(BASE_H)}"
        ]
        repeat_exact = (
            repeat.get("passed") is True
            and reference.get("passed") is True
            and repeat.get("imageSHA256") == reference.get("imageSHA256")
            and repeat.get("collision", {}).get("sha256") ==
                reference.get("collision", {}).get("sha256")
            and repeat.get("collision", {}).get("statusMapSHA256") ==
                reference.get("collision", {}).get("statusMapSHA256")
        )
        report["exactRepeat"] = {
            "referenceCase":
                f"spin_{spin_label(0.9)}_h_{h_label(BASE_H)}",
            "repeatCase": repeat,
            "imageBytesExact": repeat.get("imageSHA256") ==
                reference.get("imageSHA256"),
            "collisionInfo64BytesExact":
                repeat.get("collision", {}).get("sha256") ==
                reference.get("collision", {}).get("sha256"),
            "terminalMapExact":
                repeat.get("collision", {}).get("statusMapSHA256") ==
                reference.get("collision", {}).get("statusMapSHA256"),
            "passed": repeat_exact,
        }
        report["checks"]["candidate_exact_repeat"] = repeat_exact

        legacy_omitted = run_legacy_case(
            "legacy_integrator_omitted",
            binary,
            run_dir,
            log_dir,
            explicit=False,
            timeout=args.timeout_seconds,
        )
        legacy_explicit = run_legacy_case(
            "legacy_integrator_explicit",
            binary,
            run_dir,
            log_dir,
            explicit=True,
            timeout=args.timeout_seconds,
        )
        legacy_exact = (
            legacy_omitted.get("passed") is True
            and legacy_explicit.get("passed") is True
            and legacy_omitted.get("imageSHA256") ==
                legacy_explicit.get("imageSHA256")
            and legacy_omitted.get("collisionSHA256") ==
                legacy_explicit.get("collisionSHA256")
        )
        report["defaultLegacyEquality"] = {
            "omitted": legacy_omitted,
            "explicit": legacy_explicit,
            "imageBytesExact": legacy_omitted.get("imageSHA256") ==
                legacy_explicit.get("imageSHA256"),
            "collisionInfo64BytesExact":
                legacy_omitted.get("collisionSHA256") ==
                legacy_explicit.get("collisionSHA256"),
            "passed": legacy_exact,
        }
        report["checks"][
            "default_omitted_equals_explicit_legacy_without_candidate_kernels"
        ] = legacy_exact

        negative_dir = run_dir / "negative_admission"
        negative_dir.mkdir()

        def negative_base(name: str) -> tuple[list[str], Path, Path]:
            directory = negative_dir / name
            directory.mkdir()
            output = directory / "must_not_exist.png"
            collisions = directory / "must_not_exist.collisions.bin"
            return candidate_command(
                binary,
                spin=0.9,
                h=BASE_H,
                output=output,
                collisions=collisions,
            ), output, collisions

        negative_specs: list[
            tuple[str, list[str], str, Path, Path]
        ] = []

        command, output, collisions = negative_base("tol_1e_5")
        command = replace_option(command, "--kerr-tol", "1e-5")
        negative_specs.append((
            "tol_1e_5",
            command,
            "requires --kerr-tol 1e-6",
            output,
            collisions,
        ))

        command, output, collisions = negative_base("wrong_metric")
        command = replace_option(command, "--metric", "schwarzschild")
        command = replace_option(command, "--spin", "0")
        negative_specs.append((
            "wrong_metric",
            command,
            "requires --metric kerr",
            output,
            collisions,
        ))

        command, output, collisions = negative_base("no_terminal_debug")
        command = replace_option(command, "--realism-debug", "off")
        negative_specs.append((
            "no_terminal_debug",
            command,
            "requires --realism-debug ray-terminal or ray-terminal-diagnostics",
            output,
            collisions,
        ))

        command, output, collisions = negative_base("background_enabled")
        command = replace_option(command, "--background", "stars")
        negative_specs.append((
            "background_enabled",
            command,
            "requires --background off",
            output,
            collisions,
        ))

        command, output, collisions = negative_base("taa_enabled")
        command.extend(["--taa-samples", "2"])
        negative_specs.append((
            "taa_enabled",
            command,
            "requires one pinhole ray per pixel",
            output,
            collisions,
        ))

        command, output, collisions = negative_base(
            "collision_evidence_discarded"
        )
        command.remove("--debug")
        negative_specs.append((
            "collision_evidence_discarded",
            command,
            "requires --debug so CollisionInfo64",
            output,
            collisions,
        ))

        command, output, collisions = negative_base(
            "unvalidated_observer_frame"
        )
        command = replace_option(command, "--observer-frame", "zamo")
        negative_specs.append((
            "unvalidated_observer_frame",
            command,
            "currently requires --observer-frame static",
            output,
            collisions,
        ))

        negative_cases = {
            name: run_negative_case(
                f"negative_{name}",
                command,
                expected,
                output,
                collisions,
                log_dir,
                timeout=args.timeout_seconds,
            )
            for name, command, expected, output, collisions in negative_specs
        }
        command, output, collisions = negative_base(
            "explicit_metallib_override"
        )
        negative_cases["explicit_metallib_override"] = run_negative_case(
            "negative_explicit_metallib_override",
            command,
            (
                "cartesian-ks-candidate requires the executable-adjacent "
                "manifest-bound safe-precise renderer product pair"
            ),
            output,
            collisions,
            log_dir,
            timeout=args.timeout_seconds,
            environment_overlay={
                "BH_METALLIB_PATH": str(Path(product["metallib"])),
            },
        )
        missing_value_dir = negative_dir / "missing_integrator_value"
        missing_value_dir.mkdir()
        missing_value_output = missing_value_dir / "must_not_exist.png"
        missing_value_collisions = (
            missing_value_dir / "must_not_exist.collisions.bin"
        )
        negative_cases["missing_integrator_value"] = run_negative_case(
            "negative_missing_integrator_value",
            [str(binary), "--geodesic-integrator"],
            "--geodesic-integrator requires a value",
            missing_value_output,
            missing_value_collisions,
            log_dir,
            timeout=args.timeout_seconds,
        )
        report["negativeAdmissionCases"] = negative_cases
        report["checks"]["negative_admission_fails_closed"] = all(
            case["passed"] for case in negative_cases.values()
        )

        product_paths = {
            "binary": Path(product["binary"]),
            "metallib": Path(product["metallib"]),
            "pairManifest": Path(product["pairManifest"]),
            "frozenManifest": Path(product["frozenManifest"]),
        }
        expected_hashes = {
            "binary": product["binarySHA256"],
            "metallib": product["metallibSHA256"],
            "pairManifest": product["pairManifestSHA256"],
            "frozenManifest": product["frozenManifestSHA256"],
        }
        ending_hashes = {
            name: sha256_file(path) if path.is_file() else "missing"
            for name, path in product_paths.items()
        }
        report["productHashesAfterExecution"] = ending_hashes
        report["checks"]["frozen_product_unchanged_during_validation"] = (
            ending_hashes == expected_hashes
        )
    except (
        OSError,
        ValueError,
        KeyError,
        subprocess.SubprocessError,
        ValidationError,
    ) as error:
        report["fatalError"] = str(error)
        report["checks"]["execution_completed"] = False

    failures: list[str] = []
    for name, passed in report["checks"].items():
        if passed is not True:
            failures.append(name)
    for name, passed in report.get("productChecks", {}).items():
        if passed is not True:
            failures.append(f"productChecks.{name}")
    report["failures"] = failures
    report["status"] = "PASS-SCOPED" if not failures else "FAIL-PROMOTION"
    report["promotionAllowed"] = False
    report["endedUTC"] = utc_now()
    write_json(report_path, report)
    print(f"{report['status']}: {report_path}")
    return 0 if report["status"] == "PASS-SCOPED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
