#!/usr/bin/env python3
"""Validate the strictly gated RT-COV-1b production GRMHD renderer.

This validator deliberately has a narrow claim.  It builds a clean Release
product, generates a small calibrated/source-faithful exact-vector synthetic
KHARMA/IHARM-format fixture, exercises the host gate and the real FC6 Metal
render path, audits the CollisionInfo64 terminal ledger and scalar I_nu field,
and performs a three-level initial-step refinement test.

The fixture is analytic and unevolved.  Passing this validator is therefore a
production-path qualification, not agreement with an evolved GRMHD snapshot,
IPOLE, Blacklight, or an absolute-flux observation.  The report always keeps
``scientificPromotion`` and ``absoluteFluxClaimAllowed`` false.
"""

from __future__ import annotations

from metal_trace_source import read_source, trace_source_files

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import shlex
import shutil
import struct
import subprocess
import sys
import time
from typing import Any, Iterable, Mapping, Sequence


sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[1]
PRIMITIVE_VALIDATOR = ROOT / "scripts" / "validate_grmhd_primitive_vectors.py"
GRMHD_BUILDER = ROOT / "Blackhole" / "scripts" / "build_grmhd_volumes.py"
VOLUME_RT = ROOT / "Blackhole" / "Metal" / "volume_rt.metal"
GRMHD_METAL = ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "grmhd.metal"
COMMIT_METAL = ROOT / "Blackhole" / "Metal" / "VolumeTransport" / "commit.metal"
GR_MATH = ROOT / "Blackhole" / "Metal" / "gr_math.metal"
COMPOSE_HELPERS = ROOT / "Blackhole" / "Metal" / "Compose" / "helpers.metalh"
HOST_GATE = ROOT / "Blackhole" / "Sources" / "Params" / "ParamsBuilderGRMHDUnits.swift"
RENDER_SETUP = ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderSetup.swift"
RENDER_OUTPUTS = ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderOutputs.swift"

DEFAULT_OUT = Path("/private/tmp/bh_rt_covariant_grmhd_production")
DEFAULT_DERIVED = Path("/private/tmp/BlackholeDD_rt_covariant_grmhd_production")
PRODUCT_MANIFEST_NAME = "renderer_product_pair_v1.json"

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
PHYSICAL_TERMINALS = {1, 2, 3}
FAILURE_TERMINALS = {0, 4, 5, 6}

MASS_KG = 1.0e38
MDOT_KG_S = 1.0e20
SPIN = 0.7
NU_OBS_HZ = 230.0e9
COLD_INTERNAL_ENERGY_SCALE = 1.0e-6
MAGNETIZED_PRIMITIVE_FIELD_SCALE = 100.0

# Exact SI definitions expressed in Gaussian-cgs units.  The oracle remains
# binary64 even though the production CollisionInfo payload is binary32.
PLANCK_ERG_S = 6.62607015e-27
BOLTZMANN_ERG_PER_K = 1.380649e-16
SPEED_LIGHT_CM_PER_S = 2.99792458e10
BRIGHTNESS_TEMPERATURE_MAX_RELATIVE_ERROR = 5.0e-5

# These are promotion-gate thresholds, not values inferred from a run.
FINE_MEDIUM_NRMSE_LIMIT = 2.0e-2
FINE_MEDIUM_FLUX_REL_LIMIT = 1.0e-2
FINE_MEDIUM_MAX_REL_LIMIT = 5.0e-2
HIT_DISAGREEMENT_FRACTION_LIMIT = 1.0 / 256.0
REFINEMENT_CONTRACTION_SLACK = 1.10
# A small-difference plateau does not establish an asymptotic order or identify
# its cause.  It only permits a scoped pass when both consecutive differences
# are below this declared limit and all absolute image gates also pass.
DECLARED_SMALL_DIFFERENCE_PLATEAU_NRMSE = 1.0e-4
MIN_SIGNAL_PIXEL_COUNT = 4
MIN_SIGNAL_PIXEL_FRACTION = 5.0e-2


class ValidationError(RuntimeError):
    """A validation, provenance, or execution failure."""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED)
    parser.add_argument(
        "--binary",
        type=Path,
        default=None,
        help=(
            "prebuilt executable for development-only preflight; this cannot "
            "satisfy the clean-Release-build gate"
        ),
    )
    parser.add_argument(
        "--hot-fixture",
        type=Path,
        default=None,
        help="optional existing directory containing vol0.bin, vol1.bin, meta.json",
    )
    parser.add_argument(
        "--cold-fixture",
        type=Path,
        default=None,
        help="optional existing cold-Theta_e fixture directory",
    )
    parser.add_argument("--width", type=int, default=16)
    parser.add_argument("--height", type=int, default=16)
    parser.add_argument("--max-steps", type=int, default=12000)
    parser.add_argument("--render-timeout", type=float, default=240.0)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_sha256(value: Any) -> str:
    return sha256_bytes(
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    )


def json_ready(value: Any) -> Any:
    """Convert evidence objects without hiding non-finite diagnostic values."""
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        if math.isnan(value):
            return "nonfinite:NaN"
        return "nonfinite:+Infinity" if value > 0.0 else "nonfinite:-Infinity"
    if isinstance(value, Mapping):
        return {str(key): json_ready(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_ready(item) for item in value]
    return value


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def is_under_private_tmp(path: Path) -> bool:
    resolved = path.expanduser().resolve()
    private_tmp = Path("/private/tmp").resolve()
    try:
        resolved.relative_to(private_tmp)
    except ValueError:
        return False
    return resolved != private_tmp


def reset_tmp_directory(path: Path, *, label: str) -> Path:
    resolved = path.expanduser().resolve()
    if not is_under_private_tmp(resolved):
        raise ValidationError(f"{label} must be a child of /private/tmp: {resolved}")
    if resolved.exists() and resolved.is_symlink():
        raise ValidationError(f"refusing to remove symlinked {label}: {resolved}")
    shutil.rmtree(resolved, ignore_errors=True)
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def load_module(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValidationError(f"failed to import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def command_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("BH_METALLIB_PATH", None)
    environment["BH_TRACE_PIPELINES"] = "1"
    developer = Path("/Applications/Xcode.app/Contents/Developer")
    if developer.is_dir():
        environment["DEVELOPER_DIR"] = str(developer)
    return environment


def run_logged(
    command: Sequence[str],
    *,
    log: Path,
    timeout: float,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            list(command),
            cwd=ROOT,
            env=dict(env) if env is not None else None,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            "$ " + shlex.join(command) + "\n\nTIMEOUT\n"
            + f"timeoutSeconds={timeout}\nstdout:\n{exc.stdout or ''}\n"
            + f"stderr:\n{exc.stderr or ''}\n",
            encoding="utf-8",
        )
        raise ValidationError(f"command timed out after {timeout}s: {shlex.join(command)}") from exc
    elapsed = time.perf_counter() - started
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        "$ " + shlex.join(command)
        + f"\n\nelapsedSeconds={elapsed:.9f}\nreturnCode={completed.returncode}\n"
        + "\nSTDOUT\n" + completed.stdout
        + "\nSTDERR\n" + completed.stderr,
        encoding="utf-8",
    )
    return completed


def git_snapshot(out_dir: Path, label: str) -> dict[str, Any]:
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    status = subprocess.run(
        ["git", "status", "--porcelain=v1"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    status_path = out_dir / f"git_status_{label}.txt"
    status_path.write_text(status.stdout, encoding="utf-8")
    source_paths = (
        *trace_source_files(VOLUME_RT),
        GRMHD_METAL,
        COMMIT_METAL,
        GR_MATH,
        COMPOSE_HELPERS,
        HOST_GATE,
        RENDER_SETUP,
        RENDER_OUTPUTS,
        GRMHD_BUILDER,
        Path(__file__).resolve(),
    )
    source_hashes = {
        str(path.relative_to(ROOT)): sha256_file(path)
        for path in source_paths
        if path.is_file()
    }
    return {
        "head": head.stdout.strip() if head.returncode == 0 else None,
        "headReturnCode": head.returncode,
        "dirty": bool(status.stdout),
        "statusPath": str(status_path),
        "statusSHA256": sha256_file(status_path),
        "sourceHashes": source_hashes,
        "sourceAggregateSHA256": canonical_sha256(source_hashes),
    }


def build_release(derived_data: Path, log_dir: Path) -> tuple[Path, dict[str, Any]]:
    derived = reset_tmp_directory(derived_data, label="derived-data directory")
    command = [
        "xcodebuild",
        "-project",
        "Blackhole.xcodeproj",
        "-scheme",
        "Blackhole",
        "-configuration",
        "Release",
        "-derivedDataPath",
        str(derived),
        "CODE_SIGNING_ALLOWED=NO",
        "build",
    ]
    started = utc_now()
    proc = run_logged(
        command,
        log=log_dir / "xcodebuild_release.log",
        timeout=1200.0,
        env=command_environment(),
    )
    ended = utc_now()
    if proc.returncode != 0:
        raise ValidationError("clean Release xcodebuild failed; inspect xcodebuild_release.log")
    product_dir = derived / "Build" / "Products" / "Release"
    binary = product_dir / "Blackhole"
    if not binary.is_file():
        raise ValidationError(f"Release executable is missing: {binary}")
    return binary, {
        "cleanDerivedData": True,
        "configuration": "Release",
        "command": command,
        "startedUTC": started,
        "endedUTC": ended,
        "log": str(log_dir / "xcodebuild_release.log"),
        "returnCode": proc.returncode,
    }


def product_provenance(binary: Path) -> dict[str, Any]:
    binary = binary.expanduser().resolve()
    metallib = binary.with_name("default.metallib")
    manifest = binary.with_name(PRODUCT_MANIFEST_NAME)
    if not binary.is_file() or not metallib.is_file() or not manifest.is_file():
        raise ValidationError(
            "renderer product must contain Blackhole, default.metallib, and "
            f"{PRODUCT_MANIFEST_NAME} in one directory"
        )
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    binary_hash = sha256_file(binary)
    metallib_hash = sha256_file(metallib)
    manifest_hash = sha256_file(manifest)
    manifest_valid = (
        payload.get("schema") == "blackhole-renderer-product-pair-v1"
        and payload.get("executableFileName") == binary.name
        and payload.get("metalLibraryFileName") == metallib.name
        and payload.get("executableSHA256") == binary_hash
        and payload.get("metalLibrarySHA256") == metallib_hash
        and payload.get("metalMathMode") == "safe-precise"
    )
    return {
        "binary": str(binary),
        "binaryBytes": binary.stat().st_size,
        "binarySHA256": binary_hash,
        "metallib": str(metallib),
        "metallibBytes": metallib.stat().st_size,
        "metallibSHA256": metallib_hash,
        "manifest": str(manifest),
        "manifestBytes": manifest.stat().st_size,
        "manifestSHA256": manifest_hash,
        "manifestPayload": payload,
        "manifestValid": manifest_valid,
    }


def product_unchanged(product: Mapping[str, Any]) -> bool:
    paths_and_hashes = (
        (Path(str(product["binary"])), str(product["binarySHA256"])),
        (Path(str(product["metallib"])), str(product["metallibSHA256"])),
        (Path(str(product["manifest"])), str(product["manifestSHA256"])),
    )
    return all(path.is_file() and sha256_file(path) == expected for path, expected in paths_and_hashes)


def builder_args() -> list[str]:
    return [
        "--primitive-vector-mode", "exact",
        "--source-fidelity-policy", "source-faithful",
        "--physical-units", "calibrated",
        "--black-hole-mass-kg", f"{MASS_KG:.17g}",
        "--target-mdot-kg-s", f"{MDOT_KG_S:.17g}",
        "--eddington-efficiency", "0.1",
        "--mdot-code", "0.02",
        "--mdot-code-provenance",
        "RT-COV-1b synthetic fixture: declared time-averaged inward horizon mass flux",
        "--composition", "fully-ionized-h-he",
        "--hydrogen-mass-fraction", "1.0",
        "--electron-model", "eht-r-beta-v1",
        "--electron-r-low", "1",
        "--electron-r-high", "20",
        "--adiabatic-gamma", "1.3333333333333333",
    ]


def copy_fixture(source: Path, destination: Path) -> None:
    source = source.expanduser().resolve()
    required = (source / "vol0.bin", source / "vol1.bin", source / "meta.json")
    if not all(path.is_file() for path in required):
        raise ValidationError(f"fixture is incomplete: {source}")
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(required[0], destination / "vol0.bin")
    shutil.copy2(required[1], destination / "vol1.bin")
    metadata = json.loads(required[2].read_text(encoding="utf-8"))
    metadata["vol0"] = str((destination / "vol0.bin").resolve())
    metadata["vol1"] = str((destination / "vol1.bin").resolve())
    provenance = metadata.get("volumeProvenanceV1", {})
    provenance["vol0ByteCount"] = (destination / "vol0.bin").stat().st_size
    provenance["vol1ByteCount"] = (destination / "vol1.bin").stat().st_size
    provenance["vol0SHA256"] = sha256_file(destination / "vol0.bin")
    provenance["vol1SHA256"] = sha256_file(destination / "vol1.bin")
    metadata["volumeProvenanceV1"] = provenance
    (destination / "meta.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def find_fixture_python() -> tuple[list[str], dict[str, Any]]:
    candidates: list[list[str]] = []
    configured = os.environ.get("BH_SCIENCE_PYTHON", "").strip()
    if configured:
        candidates.append([str(Path(configured).expanduser())])
    if Path("/usr/bin/arch").is_file() and Path("/usr/bin/python3").is_file():
        candidates.append(["/usr/bin/arch", "-arm64", "/usr/bin/python3"])
    candidates.extend(
        (
            [sys.executable],
            ["/usr/bin/python3"],
            [str(ROOT / ".venv" / "bin" / "python3")],
            ["/opt/homebrew/bin/python3"],
            ["/usr/local/bin/python3"],
        )
    )
    attempts: list[dict[str, Any]] = []
    seen: set[str] = set()
    probe = (
        "import json,sys,numpy,h5py; "
        "print(json.dumps({'executable':sys.executable,'python':sys.version,"
        "'numpy':numpy.__version__,'h5py':h5py.__version__},sort_keys=True))"
    )
    for prefix in candidates:
        label = shlex.join(prefix)
        executable = Path(prefix[0])
        if label in seen or not executable.is_file() or not os.access(executable, os.X_OK):
            continue
        seen.add(label)
        completed = subprocess.run(
            prefix + ["-c", probe],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        attempt: dict[str, Any] = {
            "candidate": label,
            "returnCode": completed.returncode,
            "stderr": completed.stderr,
        }
        if completed.returncode == 0:
            try:
                payload = json.loads(completed.stdout)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, dict):
                attempt["dependencyVersions"] = payload
                attempts.append(attempt)
                return prefix, {
                    "selected": label,
                    "dependencyVersions": payload,
                    "attempts": attempts,
                }
        attempts.append(attempt)
    raise ValidationError(
        "no Python runtime with importable numpy+h5py was found; set "
        "BH_SCIENCE_PYTHON or provide both --hot-fixture and --cold-fixture"
    )


def fixture_worker(
    fixture_root: Path,
    need_hot: bool,
    need_cold: bool,
    need_magnetized: bool,
) -> int:
    """Internal numpy+h5py worker; the top-level validator stays dependency-free."""
    fixture_root.mkdir(parents=True, exist_ok=True)
    primitive = load_module(PRIMITIVE_VALIDATOR, "rt_cov_1b_primitive_fixture_worker")
    source = fixture_root / "synthetic_fmks_a07.h5"
    primitive._write_fixture(source)
    if need_hot:
        primitive._run_builder(source, fixture_root / "hot", builder_args())
    if need_cold:
        cold_source = fixture_root / "synthetic_fmks_a07_cold.h5"
        primitive._write_fixture(cold_source)
        with primitive.h5py.File(cold_source, "r+") as h5:
            prims = h5["prims"]
            prims[..., 1] = prims[..., 1] * COLD_INTERNAL_ENERGY_SCALE
        primitive._run_builder(cold_source, fixture_root / "cold", builder_args())
    if need_magnetized:
        magnetized_source = fixture_root / "synthetic_fmks_a07_magnetized.h5"
        primitive._write_fixture(magnetized_source)
        with primitive.h5py.File(magnetized_source, "r+") as h5:
            prims = h5["prims"]
            prims[..., 5:8] = (
                prims[..., 5:8] * MAGNETIZED_PRIMITIVE_FIELD_SCALE
            )
        primitive._run_builder(
            magnetized_source,
            fixture_root / "magnetized",
            builder_args(),
        )
    print(
        json.dumps(
            {
                "status": "PASS",
                "source": str(source),
                "sourceSHA256": sha256_file(source),
                "generatedHot": need_hot,
                "generatedCold": need_cold,
                "generatedMagnetized": need_magnetized,
                "magnetizedPrimitiveFieldScale": MAGNETIZED_PRIMITIVE_FIELD_SCALE,
            },
            sort_keys=True,
        )
    )
    return 0


def prepare_fixtures(
    fixture_root: Path,
    hot_existing: Path | None,
    cold_existing: Path | None,
) -> dict[str, Any]:
    fixture_root.mkdir(parents=True, exist_ok=True)
    hot = fixture_root / "hot"
    cold = fixture_root / "cold"
    magnetized = fixture_root / "magnetized"
    source = fixture_root / "synthetic_fmks_a07.h5"
    if hot_existing is not None:
        copy_fixture(hot_existing, hot)
    if cold_existing is not None:
        copy_fixture(cold_existing, cold)
    dependency: dict[str, Any]
    if hot_existing is None or cold_existing is None or not magnetized.is_dir():
        interpreter_prefix, dependency = find_fixture_python()
        command = interpreter_prefix + [
            str(Path(__file__).resolve()),
            "--_fixture-worker",
            str(fixture_root),
            "1" if hot_existing is None else "0",
            "1" if cold_existing is None else "0",
            "1",
        ]
        worker_log = fixture_root / "fixture_worker.log"
        completed = run_logged(
            command,
            log=worker_log,
            timeout=300.0,
            env=command_environment(),
        )
        if completed.returncode != 0:
            raise ValidationError(
                "numpy+h5py fixture worker failed; inspect " + str(worker_log)
            )
        dependency["workerCommand"] = command
        dependency["workerLog"] = str(worker_log)
        dependency["workerLogSHA256"] = sha256_file(worker_log)
    else:
        dependency = {
            "selected": None,
            "reason": "both fixtures were supplied; numpy+h5py was not imported or required",
            "attempts": [],
        }
    return {
        "hot": hot,
        "cold": cold,
        "magnetized": magnetized,
        "source": source if source.is_file() else None,
        "sourceKind": (
            "synthetic-analytic-unevolved-KHARMA/IHARM-format-fixture; "
            "not an evolved external GRMHD snapshot"
        ),
        "generator": str(PRIMITIVE_VALIDATOR),
        "generatorSHA256": sha256_file(PRIMITIVE_VALIDATOR),
        "builder": str(GRMHD_BUILDER),
        "builderSHA256": sha256_file(GRMHD_BUILDER),
        "hotBuilderArgs": builder_args(),
        "coldBuilderArgs": builder_args(),
        "magnetizedBuilderArgs": builder_args(),
        "coldInternalEnergyScale": COLD_INTERNAL_ENERGY_SCALE,
        "magnetizedPrimitiveFieldScale": MAGNETIZED_PRIMITIVE_FIELD_SCALE,
        "dependencyRuntime": dependency,
    }


def inspect_fixture(directory: Path) -> dict[str, Any]:
    meta_path = directory / "meta.json"
    vol0_path = directory / "vol0.bin"
    vol1_path = directory / "vol1.bin"
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    r = int(metadata["r"])
    phi = int(metadata["phi"])
    z = int(metadata["z"])
    expected_bytes = r * phi * z * 16
    vol0 = vol0_path.read_bytes()
    vol1 = vol1_path.read_bytes()
    thetae: list[float] = []
    sigma: list[float] = []
    finite = len(vol0) == expected_bytes and len(vol1) == expected_bytes
    if finite:
        for offset in range(0, len(vol0), 16):
            log_thetae = struct.unpack_from("<f", vol0, offset + 4)[0]
            try:
                value = math.exp(log_thetae)
            except OverflowError:
                value = math.inf
            thetae.append(value)
            finite = finite and math.isfinite(log_thetae) and math.isfinite(value)
            rho = math.exp(struct.unpack_from("<f", vol0, offset)[0])
            b_r, b_phi, b_z = struct.unpack_from("<3f", vol1, offset + 4)
            sigma_value = (b_r * b_r + b_phi * b_phi + b_z * b_z) / rho
            sigma.append(sigma_value)
            finite = finite and math.isfinite(rho) and rho > 0.0
            finite = finite and math.isfinite(sigma_value) and sigma_value >= 0.0
    provenance = metadata.get("volumeProvenanceV1", {})
    exact_channels = (
        metadata.get("vol0Channels")
        == ["log_rho", "log_thetae", "beta_normal_R", "beta_normal_phi"]
        and metadata.get("vol1Channels")
        == ["beta_normal_z", "b_comoving_R", "b_comoving_phi", "b_comoving_z"]
    )
    return {
        "directory": str(directory),
        "metadata": str(meta_path),
        "metadataSHA256": sha256_file(meta_path),
        "vol0": str(vol0_path),
        "vol0Bytes": vol0_path.stat().st_size,
        "vol0SHA256": sha256_file(vol0_path),
        "vol1": str(vol1_path),
        "vol1Bytes": vol1_path.stat().st_size,
        "vol1SHA256": sha256_file(vol1_path),
        "dimensions": [r, phi, z],
        "expectedBytesPerVolume": expected_bytes,
        "byteCountsValid": (
            vol0_path.stat().st_size == expected_bytes
            and vol1_path.stat().st_size == expected_bytes
        ),
        "hashesBound": (
            provenance.get("vol0SHA256") == sha256_file(vol0_path)
            and provenance.get("vol1SHA256") == sha256_file(vol1_path)
            and provenance.get("vol0ByteCount") == expected_bytes
            and provenance.get("vol1ByteCount") == expected_bytes
        ),
        "finitePositiveThetaeField": (
            finite and len(thetae) == r * phi * z and min(thetae, default=0.0) > 0.0
        ),
        "thetaeMinimum": min(thetae) if thetae else math.nan,
        "thetaeMaximum": max(thetae) if thetae else math.nan,
        "thetaeFractionAtOrBelowThree": (
            sum(value <= 3.0 for value in thetae) / len(thetae) if thetae else math.nan
        ),
        "allThetaeStrictlyAboveThree": (
            bool(thetae) and finite and min(thetae) > 3.0
        ),
        "sigmaMinimum": min(sigma) if sigma else math.nan,
        "sigmaMaximum": max(sigma) if sigma else math.nan,
        "sigmaFractionAboveOne": (
            sum(value > 1.0 for value in sigma) / len(sigma) if sigma else math.nan
        ),
        "exactChannels": exact_channels,
        "exactPrimitiveMetadata": (
            metadata.get("primitiveVectorTransform", {}).get("resolved")
            == "exact-harm-utilde-ct-b"
            and metadata.get("primitiveVectorTransform", {}).get("storedVectorSourceFaithful")
            is True
            and metadata.get("sourceFidelity", {}).get("sourceFieldsFaithful") is True
            and metadata.get("sourceFidelity", {}).get("postprocessModified") is False
        ),
        "sourceSpin": metadata.get("sourceFormat", {}).get("spin"),
        "sourcePath": metadata.get("source"),
        "physicalUnitsCalibrated": metadata.get("physicalUnitsV1", {}).get("calibrated"),
        "sidecarAbsoluteFluxClaimAllowed": metadata.get("physicalUnitsV1", {}).get(
            "absoluteFluxClaimAllowed"
        ),
    }


def render_options(
    fixture: Path,
    *,
    width: int,
    height: int,
    max_steps: int,
    h: float,
    output: Path,
    transfer: str,
    readback: Path | None = None,
    overrides: Mapping[str, str] | None = None,
    additions: Sequence[str] = (),
) -> list[str]:
    metadata = json.loads((fixture / "meta.json").read_text(encoding="utf-8"))
    options: dict[str, str] = {
        "--width": str(width),
        "--height": str(height),
        "--preset": "fast",
        "--disk-mode": "grmhd",
        "--disk-vol0": str((fixture / "vol0.bin").resolve()),
        "--disk-vol1": str((fixture / "vol1.bin").resolve()),
        "--disk-meta": str((fixture / "meta.json").resolve()),
        "--disk-volume-r": str(int(metadata["r"])),
        "--disk-volume-phi": str(int(metadata["phi"])),
        "--disk-volume-z": str(int(metadata["z"])),
        "--bh-mass": f"{MASS_KG:.17g}",
        "--metric": "kerr",
        "--spin": f"{SPIN:.17g}",
        "--camX": "10",
        "--camY": "0",
        "--camZ": "3",
        "--fov": "58",
        "--observer-frame": "zamo",
        "--presentation-mode": "scientific",
        "--look": "linear",
        "--background": "off",
        "--visible-mode": "off",
        "--disk-polarized-rt": "off",
        "--photosphere-rho-threshold": "0",
        "--ray-bundle": "off",
        "--disk-precision-texture": "0",
        "--disk-precision-clouds": "off",
        "--disk-cloud-coverage": "0",
        "--disk-cloud-optical-depth": "0",
        "--disk-cloud-porosity": "0",
        "--disk-cloud-shadow-strength": "0",
        "--disk-grmhd-density-scale": "1",
        "--disk-grmhd-b-scale": "1",
        "--disk-grmhd-emission-scale": "1",
        "--disk-grmhd-absorption-scale": "1",
        "--disk-grmhd-vel-scale": "1",
        "--grmhd-transport-alpha-scale": "1",
        "--grmhd-branch-isolation": "off",
        "--grmhd-smooth-weight": "constant",
        "--grmhd-smooth-emission-scale": "1",
        "--grmhd-cloud-emission-scale": "1",
        "--disk-grmhd-debug": "off",
        "--nu-obs-hz": f"{NU_OBS_HZ:.17g}",
        "--maxSteps": str(max_steps),
        "--h": f"{h:.17g}",
        "--grmhd-covariant-transfer": transfer,
        "--output": str(output.resolve()),
    }
    if readback is not None:
        options["--grmhd-units-readback"] = str(readback.resolve())
    if overrides:
        options.update({str(key): str(value) for key, value in overrides.items()})
    args: list[str] = []
    for key, value in options.items():
        args.extend((key, value))
    args.append("--debug")
    args.extend(additions)
    return args


def output_family(output: Path) -> list[Path]:
    if output.suffix.lower() == ".bin":
        image = output.with_suffix(".png")
    else:
        image = output.with_name(output.stem + ".png")
    return [output, Path(str(output) + ".json"), image]


def process_record(
    proc: subprocess.CompletedProcess[str],
    command: Sequence[str],
    log: Path,
) -> dict[str, Any]:
    return {
        "command": list(command),
        "returnCode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "log": str(log),
        "logSHA256": sha256_file(log),
    }


def run_readback_case(
    binary: Path,
    fixture: Path,
    case_root: Path,
    name: str,
    *,
    transfer: str,
    overrides: Mapping[str, str] | None = None,
    additions: Sequence[str] = (),
    timeout: float,
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    output = case_root / f"{name}.bin"
    readback = case_root / f"{name}.readback.json"
    command = [str(binary)] + render_options(
        fixture,
        width=1,
        height=1,
        max_steps=1,
        h=0.01,
        output=output,
        transfer=transfer,
        readback=readback,
        overrides=overrides,
        additions=additions,
    )
    log = case_root / "logs" / f"{name}.log"
    proc = run_logged(command, log=log, timeout=timeout, env=command_environment())
    artifacts = output_family(output)
    record = process_record(proc, command, log)
    record.update(
        {
            "readback": str(readback),
            "readbackExists": readback.is_file(),
            "readbackPayload": (
                json.loads(readback.read_text(encoding="utf-8"))
                if readback.is_file()
                else None
            ),
            "unexpectedRenderArtifacts": [str(path) for path in artifacts if path.exists()],
        }
    )
    return proc, record


def strict_readback_valid(
    record: Mapping[str, Any],
    *,
    requested: str,
    enabled: bool,
    metadata_sha: str,
    product: Mapping[str, Any],
) -> bool:
    report = record.get("readbackPayload")
    if not isinstance(report, dict):
        return False
    theta_range = report.get("thetaeRange", [])
    strict = enabled
    expected_status = {
        ("auto", True): "auto-enabled-strict-v1",
        ("on", True): "explicit-enabled-strict-v1",
        ("off", False): "explicit-off",
    }.get((requested, enabled))
    return (
        record.get("returnCode") == 0
        and record.get("unexpectedRenderArtifacts") == []
        and report.get("schema") == "grmhdPhysicalUnitsMetalReadbackV1"
        and report.get("status") == "PASS"
        and report.get("traceBinding") == "GRMHDPhysicalUnitsV1/96-byte/buffer5"
        and report.get("calibrated") is True
        and report.get("exactPrimitiveVectors") is True
        and report.get("finitePositiveThetaeField") is True
        and len(theta_range) == 2
        and float(theta_range[0]) > 0.0
        and report.get("metadataSHA256") == metadata_sha
        and report.get("covariantTransferRequested") == requested
        and report.get("covariantTransferEnabled") is enabled
        and report.get("covariantTransferStatus") == expected_status
        and report.get("metalFunctionConstantCovariantGRMHDRT") == int(enabled)
        and report.get("covariantRuntimeContract")
        == ("runtime-gated-rt-cov-1b-candidate-v1" if strict else "not-active")
        and report.get("coefficientModel")
        == (
            "pinned-ipole-symphony-dexter-thermal-stokes-I"
            if strict
            else "not-active"
        )
        and report.get("coefficientApplicability")
        == (
            "hot-electron-domain-benchmark-only-not-full-snapshot-paper-grade"
            if strict
            else "not-active"
        )
        and (
            (
                isinstance(report.get("coefficientDomain"), dict)
                and report["coefficientDomain"].get("thetae")
                == "Theta_e>3-strict-after-local-interpolation"
                and report["coefficientDomain"].get("frequency")
                == "nu_emit/nu_c>1-strict"
                and report["coefficientDomain"].get("outsideDomainBehavior")
                == "j_nu=alpha_nu=0-coefficient-domain-excluded-not-invalid"
                and report["coefficientDomain"].get("analyticExactZeroBoundary")
                == "ne=0-or-B=0-or-sinPitch=0-fit-not-evaluated-successful-zero-not-excluded"
                and isinstance(report.get("magnetizationPolicy"), dict)
                and report["magnetizationPolicy"].get("maximumInclusive") == "1"
                and isinstance(report.get("exclusionDebugViews"), dict)
                and report["exclusionDebugViews"]
                    .get("coefficient-domain-excluded", {})
                    .get("emit_r_norm") == "excludedSampleCount"
                and report["exclusionDebugViews"]
                    .get("magnetization-excluded", {})
                    .get("emit_z_norm") == "totalValidSamplePathRs"
            )
            if strict
            else report.get("coefficientDomain") == {"status": "not-active"}
        )
        and report.get("fullSnapshotPaperGradeClaimAllowed") is False
        and report.get("coefficientUnits")
        == ("Gaussian-cgs-per-frequency" if strict else "not-active")
        and report.get("frequencySemantics")
        == ("nu_emit=nu_obs*q_fluid/q_obs=nu_obs/g-v1" if strict else "not-active")
        and report.get("transferPrecision")
        == (
            "binary32-linear-cgs-hot-domain-coefficients-with-explicit-exclusion-ledgers-and-small-tau-series-v1"
            if strict
            else "not-active"
        )
        and report.get("observerScope")
        == ("single-instantaneous-observer-fast-light-v1" if strict else "not-active")
        and report.get("collisionTemperatureSemantics")
        == (
            "observed-single-frequency-planck-brightness-temperature-cgs-v1"
            if strict
            else "not-active"
        )
        and report.get("incidentBoundaryCondition")
        == ("zero-incident-radiance-v1" if strict else "legacy-compose-dependent")
        and report.get("absoluteFluxClaimAllowed") is False
        and report.get("classification")
        == (
            "rt-cov-1b-candidate-non-promoted"
            if strict
            else "diagnostic-physical-scale-bridge"
        )
        and str(product["metallibSHA256"]) in str(record.get("stdout", ""))
    )


def rejection_valid(
    record: Mapping[str, Any],
    *,
    expected_substring: str,
) -> bool:
    return (
        int(record.get("returnCode", 0)) != 0
        and expected_substring in str(record.get("stderr", ""))
        and record.get("readbackExists") is False
        and record.get("unexpectedRenderArtifacts") == []
    )


def collision_rows(path: Path, expected: int) -> list[dict[str, Any]]:
    payload = path.read_bytes()
    if len(payload) != expected * COLLISION64.size:
        raise ValidationError(
            f"collision byte count mismatch: {len(payload)} != {expected * COLLISION64.size}"
        )
    rows: list[dict[str, Any]] = []
    for unpacked in COLLISION64.iter_unpack(payload):
        rows.append(
            {
                "hit": int(unpacked[0]),
                "ct": float(unpacked[1]),
                "temperature": float(unpacked[2]),
                "terminal": int(unpacked[3]),
                "vDisk": tuple(float(value) for value in unpacked[4:8]),
                "directWorld": tuple(float(value) for value in unpacked[8:12]),
                "tail": tuple(float(value) for value in unpacked[12:16]),
            }
        )
    return rows


def planck_brightness_temperature_cgs_binary64(
    intensity_nu_cgs: float,
    frequency_hz: float,
) -> float:
    """Invert Planck's law without using any renderer-side approximation."""
    if (
        not math.isfinite(intensity_nu_cgs)
        or intensity_nu_cgs <= 0.0
        or not math.isfinite(frequency_hz)
        or frequency_hz <= 0.0
    ):
        return math.nan
    numerator = (
        2.0
        * PLANCK_ERG_S
        * frequency_hz
        * (frequency_hz / SPEED_LIGHT_CM_PER_S) ** 2
    )
    exponent = math.log1p(numerator / intensity_nu_cgs)
    if not math.isfinite(exponent) or exponent <= 0.0:
        return math.nan
    return PLANCK_ERG_S * frequency_hz / (BOLTZMANN_ERG_PER_K * exponent)


def brightness_temperature_oracle(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Compare every radiative hit against a binary64 cgs Planck inversion."""
    hit_count = 0
    oracle_count = 0
    comparison_count = 0
    absolute_errors: list[float] = []
    relative_errors: list[float] = []
    worst_index: int | None = None
    worst_relative = -1.0
    for index, row in enumerate(rows):
        if int(row["hit"]) == 0:
            continue
        hit_count += 1
        intensity = float(row["vDisk"][3])
        expected_temperature = planck_brightness_temperature_cgs_binary64(
            intensity,
            NU_OBS_HZ,
        )
        if not math.isfinite(expected_temperature) or expected_temperature <= 0.0:
            continue
        oracle_count += 1
        observed_temperature = float(row["temperature"])
        if not math.isfinite(observed_temperature) or observed_temperature <= 0.0:
            continue
        comparison_count += 1
        absolute_error = abs(observed_temperature - expected_temperature)
        relative_error = absolute_error / expected_temperature
        absolute_errors.append(absolute_error)
        relative_errors.append(relative_error)
        if relative_error > worst_relative:
            worst_relative = relative_error
            worst_index = index
    max_absolute = max(absolute_errors) if absolute_errors else math.nan
    max_relative = max(relative_errors) if relative_errors else math.nan
    return {
        "formula": "T_b=h*nu/(k*log1p((2*h*nu)*(nu/c)^2/I_nu))",
        "arithmetic": "python-binary64",
        "intensitySource": "CollisionInfo64.v_disk.w for hit=1 only",
        "temperatureSource": "CollisionInfo64.T for hit=1 only",
        "nonHitPolicy": "excluded",
        "frequencyHz": NU_OBS_HZ,
        "constantsCGS": {
            "planckErgS": PLANCK_ERG_S,
            "boltzmannErgPerK": BOLTZMANN_ERG_PER_K,
            "speedLightCmPerS": SPEED_LIGHT_CM_PER_S,
        },
        "hitCount": hit_count,
        "oracleCount": oracle_count,
        "comparisonCount": comparison_count,
        "maximumAbsoluteErrorK": max_absolute,
        "maximumRelativeError": max_relative,
        "meanAbsoluteErrorK": (
            math.fsum(absolute_errors) / len(absolute_errors)
            if absolute_errors
            else math.nan
        ),
        "meanRelativeError": (
            math.fsum(relative_errors) / len(relative_errors)
            if relative_errors
            else math.nan
        ),
        "worstRecordIndex": worst_index,
        "maximumRelativeErrorLimit": BRIGHTNESS_TEMPERATURE_MAX_RELATIVE_ERROR,
        "passes": (
            hit_count > 0
            and oracle_count == hit_count
            and comparison_count == hit_count
            and math.isfinite(max_relative)
            and max_relative <= BRIGHTNESS_TEMPERATURE_MAX_RELATIVE_ERROR
        ),
    }


def summarize_collision(path: Path, metadata_path: Path, width: int, height: int) -> dict[str, Any]:
    expected = width * height
    rows = collision_rows(path, expected)
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    counts = {name: 0 for name in TERMINAL_NAMES}
    unknown = 0
    all_finite = True
    hit_valid = True
    invalid_hit_count = 0
    intensities: list[float] = []
    hit_mask: list[int] = []
    terminals: list[int] = []
    accepted_steps: list[float] = []
    for row in rows:
        status = int(row["terminal"])
        hit = int(row["hit"])
        hit_valid = hit_valid and hit in (0, 1)
        if 0 <= status < len(TERMINAL_NAMES):
            counts[TERMINAL_NAMES[status]] += 1
        else:
            unknown += 1
        values: Iterable[float] = (
            row["ct"],
            row["temperature"],
            *row["vDisk"],
            *row["directWorld"],
            *row["tail"],
        )
        all_finite = all_finite and all(math.isfinite(value) for value in values)
        intensity = row["vDisk"][3] if hit != 0 else 0.0
        intensities.append(float(intensity))
        hit_mask.append(hit)
        terminals.append(status)
        accepted_steps.append(float(row["tail"][2]))  # emit_phi
        if status in FAILURE_TERMINALS and hit != 0:
            invalid_hit_count += 1
    metadata_counts = {
        name: int(metadata.get("rayTerminalCounts", {}).get(name, -1))
        for name in TERMINAL_NAMES
    }
    failure_count = sum(counts[TERMINAL_NAMES[index]] for index in FAILURE_TERMINALS)
    physical_count = sum(counts[TERMINAL_NAMES[index]] for index in PHYSICAL_TERMINALS)
    hit_intensities = [value for value, hit in zip(intensities, hit_mask) if hit]
    temperature_oracle = brightness_temperature_oracle(rows)
    return {
        "path": str(path),
        "pathSHA256": sha256_file(path),
        "metadata": str(metadata_path),
        "metadataSHA256": sha256_file(metadata_path),
        "recordCount": len(rows),
        "stride": COLLISION64.size,
        "allFloatFieldsFinite": all_finite,
        "hitFlagsValid": hit_valid,
        "terminalCounts": counts,
        "metadataTerminalCounts": metadata_counts,
        "unknownTerminalCount": unknown,
        "physicalTerminalCount": physical_count,
        "failureTerminalCount": failure_count,
        "failureTerminalHitCount": invalid_hit_count,
        "hitCount": sum(hit_mask),
        "hitFraction": sum(hit_mask) / expected,
        "positiveIntensityCount": sum(value > 0.0 for value in intensities),
        "positiveIntensityFraction": sum(value > 0.0 for value in intensities) / expected,
        "intensityFiniteNonnegative": all(
            math.isfinite(value) and value >= 0.0 for value in intensities
        ),
        "intensitySum": math.fsum(intensities),
        "intensityMaximum": max(intensities) if intensities else 0.0,
        "hitIntensityMinimum": min(hit_intensities) if hit_intensities else 0.0,
        "brightnessTemperatureOracle": temperature_oracle,
        "intensities": intensities,
        "hitMask": hit_mask,
        "terminals": terminals,
        "acceptedSteps": accepted_steps,
        "metadataPayload": metadata,
    }


def exclusion_debug_ledger_audit(
    collision_path: Path,
    metadata_path: Path,
    *,
    width: int,
    height: int,
    expected_debug_name: str,
) -> dict[str, Any]:
    """Decode the fixed CollisionInfo64 exclusion-ledger debug payload."""

    rows = collision_rows(collision_path, width * height)
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    ledger_rows: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if int(row["hit"]) == 0:
            continue
        fraction, sample_count, excluded_path_rs, total_path_rs = row["tail"]
        recomputed = excluded_path_rs / total_path_rs if total_path_rs > 0.0 else math.nan
        ledger_rows.append(
            {
                "index": index,
                "terminal": int(row["terminal"]),
                "fraction": fraction,
                "excludedSampleCount": sample_count,
                "excludedPathRs": excluded_path_rs,
                "totalValidSamplePathRs": total_path_rs,
                "recomputedFraction": recomputed,
                "fractionAbsoluteError": abs(fraction - recomputed),
                "sampleCountIsNonnegativeInteger": (
                    sample_count >= 0.0
                    and math.isfinite(sample_count)
                    and sample_count == math.floor(sample_count)
                ),
            }
        )
    finite = all(
        all(
            math.isfinite(float(row[key]))
            for key in (
                "fraction",
                "excludedSampleCount",
                "excludedPathRs",
                "totalValidSamplePathRs",
                "recomputedFraction",
                "fractionAbsoluteError",
            )
        )
        for row in ledger_rows
    )
    algebra = bool(ledger_rows) and finite and all(
        row["terminal"] in PHYSICAL_TERMINALS
        and row["sampleCountIsNonnegativeInteger"]
        and 0.0 <= row["fraction"] <= 1.0
        and row["excludedSampleCount"] > 0.0
        and row["excludedPathRs"] > 0.0
        and row["totalValidSamplePathRs"] > 0.0
        and row["excludedPathRs"]
        <= row["totalValidSamplePathRs"] * (1.0 + 2.0e-6)
        and row["fractionAbsoluteError"] <= 2.0e-6
        for row in ledger_rows
    )
    all_path_excluded = bool(ledger_rows) and min(
        row["fraction"] for row in ledger_rows
    ) >= 1.0 - 2.0e-6
    metadata_ok = (
        metadata.get("diskGrmhdDebug") == expected_debug_name
        and metadata.get("grmhdCovariantTransferEnabled") is True
        and metadata.get("metalFunctionConstantCovariantGRMHDRT") == 1
        and metadata.get("metalFunctionConstantTraceDebugOff") == 0
        and metadata.get("grmhdFullSnapshotPaperGradeClaimAllowed") is False
        and "excludedSampleCount"
        in str(metadata.get("grmhdCovariantExclusionDebugViews", ""))
    )
    return {
        "passed": algebra and all_path_excluded and metadata_ok,
        "expectedDebugName": expected_debug_name,
        "collisionInfo64Payload": {
            "noise": "excludedPathRs/totalValidSamplePathRs",
            "emit_r_norm": "excludedSampleCount",
            "emit_phi": "excludedPathRs",
            "emit_z_norm": "totalValidSamplePathRs",
        },
        "hitLedgerRows": len(ledger_rows),
        "allFinite": finite,
        "ledgerAlgebraPassed": algebra,
        "allHitPathsFullyExcluded": all_path_excluded,
        "metadataPassed": metadata_ok,
        "rows": ledger_rows,
    }


def invariant_dense_debug_ledger_audit(
    count_collision_path: Path,
    count_metadata_path: Path,
    correction_collision_path: Path,
    correction_metadata_path: Path,
    *,
    width: int,
    height: int,
) -> dict[str, Any]:
    """Cross-audit the two exact invariant-separated dense-node ledgers."""

    expected = width * height
    count_rows = collision_rows(count_collision_path, expected)
    correction_rows = collision_rows(correction_collision_path, expected)
    count_metadata = json.loads(count_metadata_path.read_text(encoding="utf-8"))
    correction_metadata = json.loads(
        correction_metadata_path.read_text(encoding="utf-8")
    )
    rows: list[dict[str, Any]] = []
    topology_identical = True
    payload_identical = True
    selected_scalar_semantics = True
    for index, (count_row, correction_row) in enumerate(
        zip(count_rows, correction_rows)
    ):
        topology_identical = topology_identical and (
            int(count_row["hit"]) == int(correction_row["hit"])
            and int(count_row["terminal"]) == int(correction_row["terminal"])
        )
        if int(count_row["hit"]) == 0:
            continue
        count_scalar, node_count, max_correction, path_rs = count_row["tail"]
        (
            correction_scalar,
            correction_node_count,
            correction_max_correction,
            correction_path_rs,
        ) = correction_row["tail"]
        row_payload_identical = (
            node_count == correction_node_count
            and max_correction == correction_max_correction
            and path_rs == correction_path_rs
        )
        row_scalar_semantics = (
            count_scalar == node_count
            and correction_scalar == correction_max_correction
        )
        payload_identical = payload_identical and row_payload_identical
        selected_scalar_semantics = (
            selected_scalar_semantics and row_scalar_semantics
        )
        rows.append(
            {
                "index": index,
                "terminal": int(count_row["terminal"]),
                "nodeCount": node_count,
                "maxRelativeMomentumCorrection": max_correction,
                "totalValidSamplePathRs": path_rs,
                "countSelectedScalar": count_scalar,
                "correctionSelectedScalar": correction_scalar,
                "payloadIdenticalAcrossViews": row_payload_identical,
                "selectedScalarSemanticsExact": row_scalar_semantics,
                "nodeCountIsNonnegativeInteger": (
                    math.isfinite(node_count)
                    and node_count >= 0.0
                    and node_count == math.floor(node_count)
                ),
            }
        )

    all_finite = bool(rows) and all(
        all(
            math.isfinite(float(row[key]))
            for key in (
                "nodeCount",
                "maxRelativeMomentumCorrection",
                "totalValidSamplePathRs",
                "countSelectedScalar",
                "correctionSelectedScalar",
            )
        )
        for row in rows
    )
    algebra = bool(rows) and all_finite and all(
        row["terminal"] in PHYSICAL_TERMINALS
        and row["nodeCountIsNonnegativeInteger"]
        and row["maxRelativeMomentumCorrection"] >= 0.0
        and row["totalValidSamplePathRs"] > 0.0
        for row in rows
    )
    positive_rows = [row for row in rows if row["nodeCount"] > 0.0]
    total_nodes = math.fsum(row["nodeCount"] for row in rows)
    maximum_correction = max(
        (row["maxRelativeMomentumCorrection"] for row in rows),
        default=0.0,
    )
    correction_bound_passed = maximum_correction <= 2.5e-4
    metadata_contract = (
        count_metadata.get("diskGrmhdDebug") == "invariant-dense-count"
        and correction_metadata.get("diskGrmhdDebug")
        == "invariant-dense-correction"
        and count_metadata.get("grmhdCovariantTransferEnabled") is True
        and correction_metadata.get("grmhdCovariantTransferEnabled") is True
        and count_metadata.get("metalFunctionConstantCovariantGRMHDRT") == 1
        and correction_metadata.get("metalFunctionConstantCovariantGRMHDRT")
        == 1
        and count_metadata.get("metalFunctionConstantTraceDebugOff") == 1
        and correction_metadata.get("metalFunctionConstantTraceDebugOff") == 1
        and "ID68=invariant-dense-count"
        in str(
            count_metadata.get(
                "grmhdCovariantInvariantDenseDebugViews", ""
            )
        )
        and "ID69=invariant-dense-correction"
        in str(
            correction_metadata.get(
                "grmhdCovariantInvariantDenseDebugViews", ""
            )
        )
    )
    passed = (
        topology_identical
        and payload_identical
        and selected_scalar_semantics
        and algebra
        and bool(positive_rows)
        and total_nodes > 0.0
        and maximum_correction > 0.0
        and correction_bound_passed
        and metadata_contract
    )
    return {
        "passed": passed,
        "collisionInfo64Payload": {
            "noise": "selectedScalar",
            "emit_r_norm": "invariantSeparatedDenseNodeCount",
            "emit_phi": "maxRelativeMomentumCorrection",
            "emit_z_norm": "totalValidSamplePathRs",
        },
        "hitLedgerRows": len(rows),
        "positiveCandidateRayCount": len(positive_rows),
        "totalInvariantSeparatedDenseNodes": total_nodes,
        "maximumRelativeMomentumCorrection": maximum_correction,
        "maximumAllowedRelativeMomentumCorrection": 2.5e-4,
        "topologyIdenticalAcrossViews": topology_identical,
        "payloadIdenticalAcrossViews": payload_identical,
        "selectedScalarSemanticsExact": selected_scalar_semantics,
        "allFinite": all_finite,
        "ledgerAlgebraPassed": algebra,
        "correctionBoundPassed": correction_bound_passed,
        "metadataContractPassed": metadata_contract,
        "rows": rows,
    }


def clean_summary_for_report(summary: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: value
        for key, value in summary.items()
        if key not in {"intensities", "hitMask", "terminals", "acceptedSteps", "metadataPayload"}
    }


def strict_render_valid(
    summary: Mapping[str, Any],
    *,
    width: int,
    height: int,
    product: Mapping[str, Any],
) -> bool:
    metadata = summary["metadataPayload"]
    expected = width * height
    required_signal_pixels = max(
        MIN_SIGNAL_PIXEL_COUNT,
        int(math.ceil(MIN_SIGNAL_PIXEL_FRACTION * expected)),
    )
    return (
        summary["recordCount"] == expected
        and summary["allFloatFieldsFinite"] is True
        and summary["hitFlagsValid"] is True
        and summary["unknownTerminalCount"] == 0
        and summary["physicalTerminalCount"] == expected
        and summary["failureTerminalCount"] == 0
        and summary["failureTerminalHitCount"] == 0
        and summary["terminalCounts"] == summary["metadataTerminalCounts"]
        and summary["hitCount"] >= required_signal_pixels
        and summary["positiveIntensityCount"] == summary["hitCount"]
        and summary["positiveIntensityCount"] >= required_signal_pixels
        and summary["hitFraction"] >= MIN_SIGNAL_PIXEL_FRACTION
        and summary["positiveIntensityFraction"] >= MIN_SIGNAL_PIXEL_FRACTION
        and summary["intensityFiniteNonnegative"] is True
        and summary["intensitySum"] > 0.0
        and summary["intensityMaximum"] > 0.0
        and summary["brightnessTemperatureOracle"]["hitCount"]
        == summary["hitCount"]
        and summary["brightnessTemperatureOracle"]["oracleCount"]
        == summary["hitCount"]
        and summary["brightnessTemperatureOracle"]["comparisonCount"]
        == summary["hitCount"]
        and summary["brightnessTemperatureOracle"]["passes"] is True
        and metadata.get("rayTerminalExpectedRays") == expected
        and metadata.get("rayTerminalConsistencyFailures") == 0
        and metadata.get("rayTerminalLedgerComplete") is True
        and metadata.get("rayTerminalDiagnosticExemption") == "none"
        and metadata.get("rayTerminalAccountingScope")
        == "collision64-host-scan-one-primary-ray-per-pixel-v1"
        and metadata.get("metric") == "kerr"
        and math.isclose(float(metadata.get("spin", math.nan)), SPIN, rel_tol=0.0, abs_tol=1e-12)
        and metadata.get("diskModel") == "grmhd_scalar_rt_v1"
        and metadata.get("diskPhysicsImplementationID")
        == "grmhd-covariant-scalar-volume-rt-v1"
        and metadata.get("grmhdCovariantTransferEnabled") is True
        and metadata.get("grmhdCovariantRuntimeContract")
        == "runtime-gated-rt-cov-1b-candidate-v1"
        and metadata.get("metalFunctionConstantCovariantGRMHDRT") == 1
        and metadata.get("metalFunctionConstantTraceDebugOff") == 1
        and metadata.get("gFactorEncoding") == "covariant_qobs_over_qfluid_v1"
        and metadata.get("collisionTemperatureEncoding")
        == "observed-single-frequency-planck-brightness-temperature-cgs-v1"
        and metadata.get("collisionTemperatureModel")
        == "planck-law-inversion-of-observed-specific-intensity-v1"
        and float(metadata.get("diskNuObsHz", math.nan)) == NU_OBS_HZ
        and metadata.get("grmhdPhysicalUnitsCalibrated") is True
        and metadata.get("grmhdExactPrimitiveVectors") is True
        and metadata.get("grmhdFinitePositiveThetaeField") is True
        and float(metadata.get("grmhdThetaeMinimum", 0.0)) > 0.0
        and metadata.get("grmhdCovariantCoefficientApplicability")
        == "hot-electron-domain-benchmark-only-not-full-snapshot-paper-grade"
        and metadata.get("grmhdCovariantThetaeDomain")
        == "Theta_e>3-strict-after-local-interpolation"
        and metadata.get("grmhdCovariantFrequencyDomain")
        == "nu_emit/nu_c>1-strict"
        and metadata.get("grmhdCovariantCoefficientExclusionBehavior")
        == "j_nu=alpha_nu=0-coefficient-domain-excluded-not-invalid"
        and metadata.get("grmhdCovariantAnalyticExactZeroBoundary")
        == "ne=0-or-B=0-or-sinPitch=0-fit-not-evaluated-successful-zero-not-excluded"
        and metadata.get("grmhdCovariantMagnetizationPolicy")
        == "sigma=b_mu*b^mu/rho<=1-inclusive-local-after-interpolation-precedence"
        and "excludedSampleCount"
        in str(metadata.get("grmhdCovariantExclusionDebugViews", ""))
        and metadata.get("grmhdFullSnapshotPaperGradeClaimAllowed") is False
        and metadata.get("grmhdAbsoluteFluxClaimAllowed") is False
        and metadata.get("visibleMode") is False
        and metadata.get("backgroundMode") == "off"
        and metadata.get("metalLibrarySHA256") == product["metallibSHA256"]
        and metadata.get("productPairManifestSHA256") == product["manifestSHA256"]
    )


def run_render_case(
    binary: Path,
    fixture: Path,
    case_root: Path,
    name: str,
    *,
    width: int,
    height: int,
    max_steps: int,
    h: float,
    timeout: float,
    overrides: Mapping[str, str] | None = None,
    additions: Sequence[str] = (),
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any] | None, dict[str, Any]]:
    output = case_root / f"{name}.bin"
    command = [str(binary)] + render_options(
        fixture,
        width=width,
        height=height,
        max_steps=max_steps,
        h=h,
        output=output,
        transfer="on",
        overrides=overrides,
        additions=additions,
    )
    log = case_root / "logs" / f"{name}.log"
    proc = run_logged(command, log=log, timeout=timeout, env=command_environment())
    metadata_path = Path(str(output) + ".json")
    summary = (
        summarize_collision(output, metadata_path, width, height)
        if output.is_file() and metadata_path.is_file()
        else None
    )
    record = process_record(proc, command, log)
    record.update(
        {
            "output": str(output),
            "outputExists": output.is_file(),
            "metadataExists": metadata_path.is_file(),
        }
    )
    return proc, summary, record


def compare_images(lhs: Mapping[str, Any], rhs: Mapping[str, Any]) -> dict[str, Any]:
    a = [float(value) for value in lhs["intensities"]]
    b = [float(value) for value in rhs["intensities"]]
    if len(a) != len(b) or not a:
        raise ValidationError("image comparison shapes differ or are empty")
    diff = [x - y for x, y in zip(a, b)]
    rms_diff = math.sqrt(math.fsum(value * value for value in diff) / len(diff))
    rms_ref = math.sqrt(math.fsum(value * value for value in b) / len(b))
    max_ref = max(abs(value) for value in b)
    flux_a = math.fsum(a)
    flux_b = math.fsum(b)
    tiny = max(abs(flux_b), rms_ref, max_ref, 1.0e-300) * 1.0e-15
    return {
        "nrmse": rms_diff / max(rms_ref, tiny),
        "fluxRelativeDifference": abs(flux_a - flux_b) / max(abs(flux_b), tiny),
        "maxRelativeDifference": max(abs(value) for value in diff) / max(max_ref, tiny),
        "hitDisagreementCount": sum(
            int(x != y) for x, y in zip(lhs["hitMask"], rhs["hitMask"])
        ),
        "hitDisagreementFraction": sum(
            int(x != y) for x, y in zip(lhs["hitMask"], rhs["hitMask"])
        ) / len(a),
        "terminalDisagreementCount": sum(
            int(x != y) for x, y in zip(lhs["terminals"], rhs["terminals"])
        ),
        "pixelCount": len(a),
        "lhsFlux": flux_a,
        "rhsFlux": flux_b,
    }


def write_metadata_variant(
    source_meta: Path,
    destination: Path,
    mutate: Any,
) -> Path:
    payload = json.loads(source_meta.read_text(encoding="utf-8"))
    mutate(payload)
    destination.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return destination


def make_partial_failure_fixture(hot: Path, destination: Path) -> dict[str, Any]:
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(hot / "vol0.bin", destination / "vol0.bin")
    shutil.copy2(hot / "vol1.bin", destination / "vol1.bin")
    metadata = json.loads((hot / "meta.json").read_text(encoding="utf-8"))
    r = int(metadata["r"])
    phi = int(metadata["phi"])
    z = int(metadata["z"])
    payload = bytearray((destination / "vol0.bin").read_bytes())
    # The volume layout is [z, phi, r, float4].  Corrupt only the inner radial
    # half so a backward ray can traverse valid outer plasma before the local
    # beta^2 < 1 device invariant fails.  This is validation-only fault
    # injection; it is not represented as a source-faithful scientific input.
    mutated_voxels = 0
    inner_count = max(1, r // 2)
    for iz in range(z):
        for iphi in range(phi):
            for ir in range(inner_count):
                voxel = (iz * phi + iphi) * r + ir
                struct.pack_into("<f", payload, voxel * 16 + 8, 1.10)
                struct.pack_into("<f", payload, voxel * 16 + 12, 1.10)
                mutated_voxels += 1
    (destination / "vol0.bin").write_bytes(payload)
    metadata["vol0"] = str((destination / "vol0.bin").resolve())
    metadata["vol1"] = str((destination / "vol1.bin").resolve())
    provenance = metadata["volumeProvenanceV1"]
    provenance["vol0ByteCount"] = len(payload)
    provenance["vol0SHA256"] = sha256_file(destination / "vol0.bin")
    provenance["vol1ByteCount"] = (destination / "vol1.bin").stat().st_size
    provenance["vol1SHA256"] = sha256_file(destination / "vol1.bin")
    (destination / "meta.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "classification": "validation-only inner-radial superluminal-beta fault injection",
        "mutatedVoxels": mutated_voxels,
        "totalVoxels": r * phi * z,
        "radialIndices": [0, inner_count - 1],
        "betaR": 1.10,
        "betaPhi": 1.10,
        "vol0SHA256": sha256_file(destination / "vol0.bin"),
        "metadataSHA256": sha256_file(destination / "meta.json"),
    }


def make_invalid_thetae_fixture(hot: Path, destination: Path) -> dict[str, Any]:
    """Inject one non-finite log-Theta_e cell for a host fail-closed test."""

    destination.mkdir(parents=True, exist_ok=True)
    shutil.copy2(hot / "vol0.bin", destination / "vol0.bin")
    shutil.copy2(hot / "vol1.bin", destination / "vol1.bin")
    payload = bytearray((destination / "vol0.bin").read_bytes())
    struct.pack_into("<f", payload, 4, math.nan)
    (destination / "vol0.bin").write_bytes(payload)
    metadata = json.loads((hot / "meta.json").read_text(encoding="utf-8"))
    metadata["vol0"] = str((destination / "vol0.bin").resolve())
    metadata["vol1"] = str((destination / "vol1.bin").resolve())
    provenance = metadata["volumeProvenanceV1"]
    provenance["vol0ByteCount"] = len(payload)
    provenance["vol0SHA256"] = sha256_file(destination / "vol0.bin")
    provenance["vol1ByteCount"] = (destination / "vol1.bin").stat().st_size
    provenance["vol1SHA256"] = sha256_file(destination / "vol1.bin")
    (destination / "meta.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return {
        "classification": "validation-only nonfinite log-Theta_e host-gate mutation",
        "mutatedVoxel": 0,
        "vol0SHA256": sha256_file(destination / "vol0.bin"),
        "metadataSHA256": sha256_file(destination / "meta.json"),
    }


def static_contract_checks() -> dict[str, bool]:
    volume = read_source(VOLUME_RT)
    grmhd = GRMHD_METAL.read_text(encoding="utf-8")
    commit = COMMIT_METAL.read_text(encoding="utf-8")
    math_source = GR_MATH.read_text(encoding="utf-8")
    compose = COMPOSE_HELPERS.read_text(encoding="utf-8")
    host = HOST_GATE.read_text(encoding="utf-8")
    setup = RENDER_SETUP.read_text(encoding="utf-8")
    outputs = RENDER_OUTPUTS.read_text(encoding="utf-8")
    production_segment_start = volume.rfind(
        "static inline bool volume_integrate_kerr_covariant_segment_v1"
    )
    production_segment_end = volume.find(
        "static inline bool trace_kerr_volume_ray", production_segment_start
    )
    production_segment = volume[
        production_segment_start:production_segment_end
    ]
    return {
        "fc6_and_exact_vector_flag_exist": (
            "FC_COVARIANT_GRMHD_RT [[function_constant(6)]]" in math_source
            and "GRMHDUnitsFlagExactPrimitiveVectors = 1u << 7" in math_source
        ),
        "production_calls_shared_covariant_segment": (
            "volume_integrate_kerr_covariant_segment_v1(" in volume
            and "rt_covariant_local_state_v1(" in volume
            and "rt_covariant_scalar_step_v1(" in volume
            and "rt_covariant_accumulate_foreground_v1(" in volume
        ),
        "production_calls_pinned_thermal_coefficient": (
            "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(" in grmhd
            and "disk_grmhd_thermal_synchrotron_dexter_i_cgs_v1(" in volume
            and "RTCovariantDexterThetaeMinimumExclusiveV1 = 3.0" in grmhd
            and "thetae > RTCovariantDexterThetaeMinimumExclusiveV1" in grmhd
            and (
                "nuHz > RTCovariantDexterNuOverNuCriticalMinimumExclusiveV1"
                in grmhd
                or (
                    "logPhysicalNuRatio > precise::log(" in grmhd
                    and
                    "RTCovariantDexterNuOverNuCriticalMinimumExclusiveV1"
                    in grmhd
                )
            )
            and "thetae = precise::exp(vol0.y);" in production_segment
            and "clamp(vol0.y" not in production_segment
        ),
        "local_sigma_and_coefficient_exclusion_ledgers_are_disjoint": all(
            token in volume + grmhd
            for token in (
                "RTCovariantGRMHDSigmaMaximumInclusiveV1 = 1.0",
                "sigma > RTCovariantGRMHDSigmaMaximumInclusiveV1",
                "A.magnetizationExcludedSamples += 1u",
                "A.coefficientDomainExcludedSamples += 1u",
                "RTCovariantThermalCoefficientDomainExcludedV1",
            )
        ),
        "exclusion_debug_payload_is_reproducible_without_abi_growth": all(
            token in commit
            for token in (
                "info.emit_r_norm = float(volumeA.coefficientDomainExcludedSamples)",
                "info.emit_phi = max(volumeA.coefficientDomainExcludedPathRs, 0.0)",
                "info.emit_r_norm = float(volumeA.magnetizationExcludedSamples)",
                "info.emit_phi = max(volumeA.magnetizationExcludedPathRs, 0.0)",
                "info.emit_z_norm = max(volumeA.pathRs, 0.0)",
                "CollisionInfo remains 64 bytes",
            )
        ),
        "failure_breaks_before_physical_terminal_commit": (
            "info.terminalStatus = RayTerminalStatusInvalidState;\n                    break;"
            in volume
            and "return physicalTerminal && trace_commit_volume_hit(" in volume
            and "if (info.hit != 0u) return;" in volume
        ),
        "collision_exports_scalar_inu_in_vdisk_w": (
            "prepared.scalarI" in commit
            and "float iNu = max(rec.v_disk.w, 0.0);" in compose
            and "return float3(iNu);" in compose
        ),
        "strict_collision_temperature_is_exact_planck_brightness_diagnostic": (
            "rt_covariant_planck_brightness_temperature_cgs_v1(" in commit
            and "scalarI, P.diskNuObsHz, brightnessT" in commit
            and "FC_COVARIANT_GRMHD_RT != 0u" in commit
            and "observed-single-frequency-planck-brightness-temperature-cgs-v1"
            in setup
            and "observed-single-frequency-planck-brightness-temperature-cgs-v1"
            in outputs
            and "planck-law-inversion-of-observed-specific-intensity-v1" in outputs
        ),
        "legacy_temperature_moment_is_scaled_and_strict_lane_never_consumes_it": (
            "float temp4Scaled;" in volume
            and "float tempScaleK;" in volume
            and "A.temp4Scaled = A.temp4Scaled * oldToNew2 * oldToNew2 + weight;"
            in volume
            and "if (FC_COVARIANT_GRMHD_RT != 0u)" in commit
            and "rt_covariant_planck_brightness_temperature_cgs_v1(" in commit
            and "relativeFourthMoment = max(volumeA.temp4Scaled * invW" in commit
        ),
        "host_gate_covers_scoped_blockers": all(
            token in host
            for token in (
                "nonzero Kerr metric specialization is required",
                "verified vol0 must contain finite positive Theta_e in every voxel",
                "exact source-faithful HARM primitive vectors are not proven",
                "all GRMHD density/B/emission/absorption/transport scales must equal exactly 1",
                "visible multi-band mode is outside single-frequency scalar v1",
                "polarized transfer is outside scalar Stokes-I v1",
                "ray-bundle tracing must not be requested for scalar v1",
                "far-boundary incident radiance is not implemented; background must be off",
                "observer worldlines are outside the single instantaneous observer scope",
                "--motion-blur-samples must equal exactly 1",
            )
        ),
        "readback_keeps_candidate_nonpromoted_and_absolute_flux_false": all(
            token in setup
            for token in (
                '"zero-incident-radiance-v1"',
                '"rt-cov-1b-candidate-non-promoted"',
                '"absoluteFluxClaimAllowed": false',
                '"fullSnapshotPaperGradeClaimAllowed": false',
                '"Theta_e>3-strict-after-local-interpolation"',
                '"nu_emit/nu_c>1-strict"',
                '"analyticExactZeroBoundary"',
                "fit-not-evaluated-successful-zero-not-excluded",
            )
        ),
        "render_metadata_exposes_runtime_contract": all(
            token in outputs
            for token in (
                "grmhdCovariantTransferEnabled",
                '"grmhd-covariant-scalar-volume-rt-v1"',
                "grmhdAbsoluteFluxClaimAllowed: false",
                "grmhdCovariantAnalyticExactZeroBoundary",
            )
        ),
    }


def artifact_manifest(out_dir: Path, product: Mapping[str, Any]) -> dict[str, Any]:
    excluded = {
        "artifact_manifest.json",
        "rt_covariant_grmhd_production_report.json",
        "rt_covariant_grmhd_production_report.sha256",
        "final_manifest.json",
        "final_manifest.sha256",
    }
    artifacts: list[dict[str, Any]] = []
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file() or path.name in excluded:
            continue
        artifacts.append(
            {
                "path": str(path),
                "relativePath": str(path.relative_to(out_dir)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    return {
        "schema": "rt-covariant-grmhd-production-artifact-manifest-v1",
        "generatedUTC": utc_now(),
        "root": str(out_dir),
        "artifacts": artifacts,
        "artifactCount": len(artifacts),
        "product": {
            "binary": product["binary"],
            "binarySHA256": product["binarySHA256"],
            "metallib": product["metallib"],
            "metallibSHA256": product["metallibSHA256"],
            "productPairManifest": product["manifest"],
            "productPairManifestSHA256": product["manifestSHA256"],
        },
    }


def main() -> int:
    args = parse_args()
    if args.width <= 0 or args.height <= 0:
        raise SystemExit("--width and --height must be positive")
    if args.width * args.height < 64:
        raise SystemExit("at least 64 pixels are required for the production/refinement gate")
    if args.max_steps < 6400:
        raise SystemExit("--max-steps must be at least 6400")
    out_dir = reset_tmp_directory(args.out_dir, label="evidence output directory")
    log_dir = out_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}
    started_utc = utc_now()

    source_before = git_snapshot(out_dir, "before")
    details["sourceBefore"] = source_before
    static_checks = static_contract_checks()
    details["staticContractChecks"] = static_checks
    checks.update({f"static_{key}": value for key, value in static_checks.items()})

    fixtures = prepare_fixtures(
        out_dir / "fixtures", args.hot_fixture, args.cold_fixture
    )
    hot = Path(fixtures["hot"])
    cold = Path(fixtures["cold"])
    magnetized = Path(fixtures["magnetized"])
    hot_info = inspect_fixture(hot)
    cold_info = inspect_fixture(cold)
    magnetized_info = inspect_fixture(magnetized)
    if fixtures["source"] is not None:
        source_path = Path(fixtures["source"])
        fixtures["source"] = str(source_path)
        fixtures["sourceSHA256"] = sha256_file(source_path)
        fixtures["sourceBytes"] = source_path.stat().st_size
    details["fixtureProvenance"] = fixtures
    details["hotFixture"] = hot_info
    details["coldFixture"] = cold_info
    details["magnetizedFixture"] = magnetized_info
    checks["hot_fixture_is_exact_calibrated_hash_bound_and_finite_positive"] = (
        hot_info["byteCountsValid"]
        and hot_info["hashesBound"]
        and hot_info["finitePositiveThetaeField"]
        and hot_info["allThetaeStrictlyAboveThree"]
        and hot_info["exactChannels"]
        and hot_info["exactPrimitiveMetadata"]
        and hot_info["physicalUnitsCalibrated"] is True
        and hot_info["sidecarAbsoluteFluxClaimAllowed"] is False
        and math.isclose(float(hot_info["sourceSpin"]), SPIN, rel_tol=0.0, abs_tol=1e-12)
    )
    checks["cold_fixture_is_hash_bound_exact_finite_positive_and_locally_excluded"] = (
        cold_info["byteCountsValid"]
        and cold_info["hashesBound"]
        and cold_info["finitePositiveThetaeField"]
        and cold_info["thetaeMaximum"] < 1.0
        and cold_info["thetaeFractionAtOrBelowThree"] == 1.0
        and cold_info["exactChannels"]
        and cold_info["exactPrimitiveMetadata"]
    )
    checks["magnetized_fixture_is_hash_bound_exact_and_sigma_excluded"] = (
        magnetized_info["byteCountsValid"]
        and magnetized_info["hashesBound"]
        and magnetized_info["finitePositiveThetaeField"]
        and magnetized_info["sigmaMinimum"] > 1.0
        and magnetized_info["sigmaFractionAboveOne"] == 1.0
        and magnetized_info["exactChannels"]
        and magnetized_info["exactPrimitiveMetadata"]
    )

    if args.binary is None:
        binary, build = build_release(args.derived_data, log_dir)
        clean_build = True
    else:
        binary = args.binary.expanduser().resolve()
        build = {
            "cleanDerivedData": False,
            "configuration": "externally supplied",
            "reason": "--binary is a development preflight and cannot prove a clean Release build",
        }
        clean_build = False
    product = product_provenance(binary)
    details["build"] = build
    details["product"] = product
    checks["clean_release_build_performed"] = clean_build
    checks["adjacent_safe_precise_product_pair_manifest_is_valid"] = bool(
        product["manifestValid"]
    )

    host_root = out_dir / "host_gate"
    host_root.mkdir(parents=True, exist_ok=True)
    host_cases: dict[str, Any] = {}
    for requested, enabled in (("auto", True), ("on", True), ("off", False)):
        name = f"hot_{requested}"
        _, record = run_readback_case(
            binary,
            hot,
            host_root,
            name,
            transfer=requested,
            timeout=min(args.render_timeout, 120.0),
        )
        host_cases[name] = record
        checks[f"host_{name}_selection_and_fc6"] = strict_readback_valid(
            record,
            requested=requested,
            enabled=enabled,
            metadata_sha=hot_info["metadataSHA256"],
            product=product,
        )

    for requested in ("auto", "on"):
        name = f"cold_{requested}"
        _, record = run_readback_case(
            binary,
            cold,
            host_root,
            name,
            transfer=requested,
            timeout=min(args.render_timeout, 120.0),
        )
        host_cases[name] = record
        checks[f"host_{name}_keeps_fc6_and_runtime_exclusion_policy"] = (
            strict_readback_valid(
                record,
                requested=requested,
                enabled=True,
                metadata_sha=cold_info["metadataSHA256"],
                product=product,
            )
            and float((record.get("readbackPayload") or {}).get("thetaeRange", [math.nan])[0])
            < 1.0
        )

    _, magnetized_on = run_readback_case(
        binary,
        magnetized,
        host_root,
        "magnetized_on",
        transfer="on",
        timeout=min(args.render_timeout, 120.0),
    )
    host_cases["magnetized_on"] = magnetized_on
    checks["host_magnetized_fixture_keeps_fc6_for_local_sigma_exclusion"] = (
        strict_readback_valid(
            magnetized_on,
            requested="on",
            enabled=True,
            metadata_sha=magnetized_info["metadataSHA256"],
            product=product,
        )
    )

    invalid_thetae_dir = host_root / "invalid_thetae_fixture"
    invalid_thetae_description = make_invalid_thetae_fixture(
        hot, invalid_thetae_dir
    )
    _, invalid_thetae_on = run_readback_case(
        binary,
        invalid_thetae_dir,
        host_root,
        "invalid_thetae_on",
        transfer="on",
        timeout=min(args.render_timeout, 120.0),
    )
    host_cases["invalid_thetae_on"] = invalid_thetae_on
    checks["host_rejects_nonfinite_thetae_as_invalid_not_domain_excluded"] = (
        rejection_valid(
            invalid_thetae_on,
            expected_substring=(
                "verified vol0 must contain finite positive Theta_e in every voxel"
            ),
        )
    )
    details["invalidThetaeHostMutation"] = invalid_thetae_description

    _, motion_on = run_readback_case(
        binary,
        hot,
        host_root,
        "motion_blur_on",
        transfer="on",
        overrides={"--motion-blur-samples": "2"},
        timeout=min(args.render_timeout, 120.0),
    )
    host_cases["motion_blur_on"] = motion_on
    checks["motion_blur_explicit_on_fails_temporal_gate_before_output"] = rejection_valid(
        motion_on,
        expected_substring=(
            "--grmhd-covariant-transfer on failed its strict RT-COV-1b temporal gate: "
            "--motion-blur-samples must equal exactly 1"
        ),
    )

    _, motion_auto = run_readback_case(
        binary,
        hot,
        host_root,
        "motion_blur_auto",
        transfer="auto",
        overrides={"--motion-blur-samples": "2"},
        timeout=min(args.render_timeout, 120.0),
    )
    host_cases["motion_blur_auto"] = motion_auto
    motion_auto_payload = motion_auto.get("readbackPayload") or {}
    checks["motion_blur_auto_falls_back_with_fc6_off"] = (
        motion_auto.get("returnCode") == 0
        and motion_auto.get("unexpectedRenderArtifacts") == []
        and motion_auto_payload.get("finitePositiveThetaeField") is True
        and motion_auto_payload.get("covariantTransferRequested") == "auto"
        and motion_auto_payload.get("covariantTransferEnabled") is False
        and motion_auto_payload.get("metalFunctionConstantCovariantGRMHDRT") == 0
        and "--motion-blur-samples must equal exactly 1"
        in motion_auto_payload.get("covariantTransferStatus", "")
        and motion_auto_payload.get("coefficientModel") == "not-active"
        and motion_auto_payload.get("absoluteFluxClaimAllowed") is False
    )

    _, worldline_on = run_readback_case(
        binary,
        hot,
        host_root,
        "worldline_acquisition_on",
        transfer="on",
        additions=(
            "--observer-worldline", "static",
            "--observer-shutter", "global",
            "--observer-start-proper-seconds", "0",
            "--observer-shutter-proper-seconds", "0.001",
            "--observer-shutter-samples", "2",
            "--observer-source-timing", "fast-light",
            "--realism-profile", "physical",
        ),
        timeout=min(args.render_timeout, 120.0),
    )
    host_cases["worldline_acquisition_on"] = worldline_on
    checks["nonzero_worldline_acquisition_explicit_on_fails_temporal_gate"] = rejection_valid(
        worldline_on,
        expected_substring=(
            "--grmhd-covariant-transfer on failed its strict RT-COV-1b temporal gate: "
            "observer worldlines are outside the single instantaneous observer scope"
        ),
    )

    mutation_meta_dir = host_root / "metadata_mutations"
    mutation_meta_dir.mkdir(parents=True, exist_ok=True)
    source_mutated_meta = write_metadata_variant(
        hot / "meta.json",
        mutation_meta_dir / "source_fidelity_false.json",
        lambda payload: payload["sourceFidelity"].update(
            {"sourceFieldsFaithful": False, "postprocessModified": True}
        ),
    )
    provenance_mutated_meta = write_metadata_variant(
        hot / "meta.json",
        mutation_meta_dir / "provenance_hash_false.json",
        lambda payload: payload["volumeProvenanceV1"].update(
            {"vol0SHA256": "00" * 32}
        ),
    )
    closure_mirror_mutated_meta = write_metadata_variant(
        hot / "meta.json",
        mutation_meta_dir / "closure_mirror_gamma_mismatch.json",
        lambda payload: payload["thetaePrescription"].update(
            {"gammaFluid": 1.4}
        ),
    )

    def mutate_both_ipole_reference_pins(payload: dict[str, Any]) -> None:
        for closure in (
            payload["thetaePrescription"],
            payload["physicalUnitsV1"]["inputs"]["electronClosure"],
        ):
            closure["referencePins"]["ipole"]["commit"] = "00" * 20

    closure_pin_mutated_meta = write_metadata_variant(
        hot / "meta.json",
        mutation_meta_dir / "closure_ipole_pin_mismatch.json",
        mutate_both_ipole_reference_pins,
    )
    mutations: dict[str, tuple[Path, Mapping[str, str], Sequence[str], str]] = {
        "spin_mismatch": (
            hot,
            {"--spin": "0.71"},
            (),
            "calibrated GRMHD physicalUnitsV1 requires the strict X=1 eht-r-beta-v1 closure contract",
        ),
        "source_fidelity": (
            hot,
            {"--disk-meta": str(source_mutated_meta)},
            (),
            "calibrated GRMHD physicalUnitsV1 requires the strict X=1 eht-r-beta-v1 closure contract",
        ),
        "provenance_hash": (
            hot,
            {"--disk-meta": str(provenance_mutated_meta)},
            (),
            "SHA-256 verification failed",
        ),
        "closure_mirror_gamma": (
            hot,
            {"--disk-meta": str(closure_mirror_mutated_meta)},
            (),
            "calibrated GRMHD physicalUnitsV1 requires the strict X=1 eht-r-beta-v1 closure contract",
        ),
        "closure_ipole_reference_pin": (
            hot,
            {"--disk-meta": str(closure_pin_mutated_meta)},
            (),
            "calibrated GRMHD physicalUnitsV1 requires the strict X=1 eht-r-beta-v1 closure contract",
        ),
        "scale": (
            hot,
            {"--disk-grmhd-density-scale": "1.0001"},
            (),
            "all GRMHD density/B/emission/absorption/transport scales must equal exactly 1",
        ),
        "background": (
            hot,
            {"--background": "stars"},
            (),
            "far-boundary incident radiance is not implemented; background must be off",
        ),
        "visible": (
            hot,
            {"--visible-mode": "on"},
            (),
            "visible multi-band mode is outside single-frequency scalar v1",
        ),
        "polarized": (
            hot,
            {"--disk-polarized-rt": "on"},
            (),
            "polarized transfer is outside scalar Stokes-I v1",
        ),
        "ray_bundle_requested": (
            hot,
            {"--ray-bundle": "on"},
            (),
            "ray-bundle tracing must not be requested for scalar v1",
        ),
        "branch_modifier": (
            hot,
            {"--grmhd-branch-isolation": "smooth"},
            (),
            "GRMHD branch isolation/weight/emission modifiers must be neutral",
        ),
        "precision_modifier": (
            hot,
            {"--disk-precision-texture": "0.5"},
            (),
            "atlas, precision texture, and cloud source modifiers must be disabled",
        ),
        "debug_modifier": (
            hot,
            {"--disk-grmhd-debug": "rho"},
            (),
            "GRMHD debug output is neither scalar Stokes-I radiance nor an allowed invariant/coefficient/sigma ledger",
        ),
    }
    for name, (fixture, overrides, additions, expected) in mutations.items():
        _, record = run_readback_case(
            binary,
            fixture,
            host_root,
            f"reject_{name}",
            transfer="on",
            overrides=overrides,
            additions=additions,
            timeout=min(args.render_timeout, 120.0),
        )
        host_cases[f"reject_{name}"] = record
        checks[f"host_rejects_{name}_before_output"] = rejection_valid(
            record, expected_substring=expected
        )
    details["hostGateCases"] = host_cases

    render_root = out_dir / "strict_renders"
    render_root.mkdir(parents=True, exist_ok=True)

    cold_proc, cold_summary, cold_record = run_render_case(
        binary,
        cold,
        render_root,
        "cold_all_coefficient_excluded",
        width=args.width,
        height=args.height,
        max_steps=args.max_steps,
        h=0.01,
        timeout=args.render_timeout,
    )
    cold_runtime_ok = False
    if cold_summary is not None:
        cold_metadata = cold_summary["metadataPayload"]
        cold_runtime_ok = (
            cold_proc.returncode == 0
            and cold_summary["recordCount"] == args.width * args.height
            and cold_summary["allFloatFieldsFinite"] is True
            and cold_summary["physicalTerminalCount"] == args.width * args.height
            and cold_summary["failureTerminalCount"] == 0
            and cold_summary["hitCount"] == 0
            and cold_summary["intensitySum"] == 0.0
            and cold_metadata.get("grmhdCovariantTransferEnabled") is True
            and cold_metadata.get("metalFunctionConstantCovariantGRMHDRT") == 1
            and cold_metadata.get("grmhdFinitePositiveThetaeField") is True
            and cold_metadata.get("grmhdCovariantCoefficientExclusionBehavior")
            == "j_nu=alpha_nu=0-coefficient-domain-excluded-not-invalid"
            and product["metallibSHA256"] in cold_proc.stdout
            and product_unchanged(product)
        )
    checks[
        "cold_finite_positive_snapshot_runs_fc6_with_zero_radiance_not_invalid"
    ] = cold_runtime_ok
    details["coldRuntimeExclusion"] = {
        "process": cold_record,
        "summary": (
            clean_summary_for_report(cold_summary)
            if cold_summary is not None
            else {"missing": True}
        ),
    }

    exclusion_debug_runs: dict[str, Any] = {}
    for debug_name, fixture in (
        ("coefficient-domain-excluded", cold),
        ("magnetization-excluded", magnetized),
    ):
        case_name = debug_name.replace("-", "_")
        debug_proc, debug_summary, debug_record = run_render_case(
            binary,
            fixture,
            render_root,
            case_name,
            width=args.width,
            height=args.height,
            max_steps=args.max_steps,
            h=0.01,
            timeout=args.render_timeout,
            overrides={"--disk-grmhd-debug": debug_name},
        )
        output_path = Path(debug_record["output"])
        metadata_path = Path(str(output_path) + ".json")
        ledger = (
            exclusion_debug_ledger_audit(
                output_path,
                metadata_path,
                width=args.width,
                height=args.height,
                expected_debug_name=debug_name,
            )
            if output_path.is_file() and metadata_path.is_file()
            else {"passed": False, "reason": "debug output is missing"}
        )
        summary_ok = (
            debug_summary is not None
            and debug_summary["allFloatFieldsFinite"] is True
            and debug_summary["physicalTerminalCount"] == args.width * args.height
            and debug_summary["failureTerminalCount"] == 0
        )
        checks[f"{case_name}_debug_exports_reproducible_disjoint_ledger"] = (
            debug_proc.returncode == 0
            and summary_ok
            and ledger["passed"] is True
            and product["metallibSHA256"] in debug_proc.stdout
            and product_unchanged(product)
        )
        exclusion_debug_runs[debug_name] = {
            "process": debug_record,
            "summary": (
                clean_summary_for_report(debug_summary)
                if debug_summary is not None
                else {"missing": True}
            ),
            "ledger": ledger,
        }
    details["exclusionDebugRuns"] = exclusion_debug_runs

    invariant_debug_runs: dict[str, Any] = {}
    invariant_debug_artifacts: dict[str, tuple[Path, Path]] = {}
    invariant_debug_summaries: dict[str, dict[str, Any] | None] = {}
    invariant_debug_processes: dict[str, subprocess.CompletedProcess[str]] = {}
    for debug_name in (
        "invariant-dense-count",
        "invariant-dense-correction",
    ):
        case_name = debug_name.replace("-", "_")
        debug_proc, debug_summary, debug_record = run_render_case(
            binary,
            hot,
            render_root,
            case_name,
            width=args.width,
            height=args.height,
            max_steps=args.max_steps,
            h=0.01,
            timeout=args.render_timeout,
            overrides={"--disk-grmhd-debug": debug_name},
        )
        output_path = Path(debug_record["output"])
        metadata_path = Path(str(output_path) + ".json")
        invariant_debug_processes[debug_name] = debug_proc
        invariant_debug_summaries[debug_name] = debug_summary
        invariant_debug_artifacts[debug_name] = (output_path, metadata_path)
        invariant_debug_runs[debug_name] = {
            "process": debug_record,
            "summary": (
                clean_summary_for_report(debug_summary)
                if debug_summary is not None
                else {"missing": True}
            ),
        }

    count_output, count_metadata = invariant_debug_artifacts[
        "invariant-dense-count"
    ]
    correction_output, correction_metadata = invariant_debug_artifacts[
        "invariant-dense-correction"
    ]
    if (
        count_output.is_file()
        and count_metadata.is_file()
        and correction_output.is_file()
        and correction_metadata.is_file()
    ):
        invariant_ledger = invariant_dense_debug_ledger_audit(
            count_output,
            count_metadata,
            correction_output,
            correction_metadata,
            width=args.width,
            height=args.height,
        )
    else:
        invariant_ledger = {
            "passed": False,
            "reason": "one or more invariant dense debug outputs are missing",
        }
    for debug_name in invariant_debug_runs:
        summary = invariant_debug_summaries[debug_name]
        proc = invariant_debug_processes[debug_name]
        summary_ok = (
            summary is not None
            and summary["allFloatFieldsFinite"] is True
            and summary["physicalTerminalCount"] == args.width * args.height
            and summary["failureTerminalCount"] == 0
        )
        checks[
            f"{debug_name.replace('-', '_')}_preserves_physical_terminal_ledger"
        ] = (
            proc.returncode == 0
            and summary_ok
            and product["metallibSHA256"] in proc.stdout
            and product_unchanged(product)
        )
    checks[
        "invariant_dense_debug_views_cross_audit_exact_usage_and_correction"
    ] = invariant_ledger["passed"] is True
    invariant_debug_runs["crossAudit"] = invariant_ledger
    details["invariantDenseDebugRuns"] = invariant_debug_runs

    # Refine from the renderer's admitted h/M ceiling.  This scored range is
    # frozen before the passing run.  An additional h/M=0.005 production
    # render below records the known non-monotone adaptive/binary32 floor; it
    # is never presented as a better result or evidence of strict order.
    levels = (("coarse", 0.04), ("medium", 0.02), ("fine", 0.01))
    floor_fine_h = 0.005
    render_summaries: dict[str, dict[str, Any]] = {}
    render_records: dict[str, dict[str, Any]] = {}
    raw_summaries: dict[str, dict[str, Any]] = {}
    for name, h in levels:
        proc, summary, record = run_render_case(
            binary,
            hot,
            render_root,
            name,
            width=args.width,
            height=args.height,
            max_steps=args.max_steps,
            h=h,
            timeout=args.render_timeout,
        )
        render_records[name] = record
        if summary is None:
            checks[f"strict_render_{name}_complete_finite_and_nonzero"] = False
            checks[
                f"strict_render_{name}_brightness_temperature_matches_binary64_planck_oracle"
            ] = False
            render_summaries[name] = {"missing": True}
            continue
        raw_summaries[name] = summary
        render_summaries[name] = clean_summary_for_report(summary)
        checks[
            f"strict_render_{name}_brightness_temperature_matches_binary64_planck_oracle"
        ] = summary["brightnessTemperatureOracle"]["passes"] is True
        checks[f"strict_render_{name}_complete_finite_and_nonzero"] = (
            proc.returncode == 0
            and strict_render_valid(
                summary, width=args.width, height=args.height, product=product
            )
            and product_unchanged(product)
            and product["metallibSHA256"] in proc.stdout
        )

    floor_proc, floor_summary, floor_record = run_render_case(
        binary,
        hot,
        render_root,
        "fine_floor_h0005",
        width=args.width,
        height=args.height,
        max_steps=args.max_steps,
        h=floor_fine_h,
        timeout=args.render_timeout,
    )
    render_records["fineFloorH0005"] = floor_record
    if floor_summary is None:
        checks["fine_floor_render_complete_finite_and_nonzero"] = False
        checks[
            "fine_floor_render_brightness_temperature_matches_binary64_planck_oracle"
        ] = False
        render_summaries["fineFloorH0005"] = {"missing": True}
    else:
        raw_summaries["fineFloorH0005"] = floor_summary
        render_summaries["fineFloorH0005"] = clean_summary_for_report(floor_summary)
        checks[
            "fine_floor_render_brightness_temperature_matches_binary64_planck_oracle"
        ] = floor_summary["brightnessTemperatureOracle"]["passes"] is True
        checks["fine_floor_render_complete_finite_and_nonzero"] = (
            floor_proc.returncode == 0
            and strict_render_valid(
                floor_summary, width=args.width, height=args.height, product=product
            )
            and product_unchanged(product)
            and product["metallibSHA256"] in floor_proc.stdout
        )

    repeat_proc, repeat_summary, repeat_record = run_render_case(
        binary,
        hot,
        render_root,
        "medium_repeat",
        width=args.width,
        height=args.height,
        max_steps=args.max_steps,
        h=0.02,
        timeout=args.render_timeout,
    )
    render_records["mediumRepeat"] = repeat_record
    repeatability: dict[str, Any] = {
        "available": repeat_summary is not None and "medium" in raw_summaries,
        "scope": "CollisionInfo64 payload only; timestamp-bearing physics JSON excluded",
    }
    repeat_ok = False
    if repeat_summary is not None:
        render_summaries["mediumRepeat"] = clean_summary_for_report(repeat_summary)
    else:
        render_summaries["mediumRepeat"] = {"missing": True}
    if repeat_summary is not None and "medium" in raw_summaries:
        original_medium = raw_summaries["medium"]
        payload_identical = (
            repeat_summary["pathSHA256"] == original_medium["pathSHA256"]
        )
        ledger_identical = (
            repeat_summary["recordCount"] == original_medium["recordCount"]
            and repeat_summary["terminalCounts"] == original_medium["terminalCounts"]
            and repeat_summary["metadataTerminalCounts"]
            == original_medium["metadataTerminalCounts"]
            and repeat_summary["terminals"] == original_medium["terminals"]
        )
        repeatability.update(
            {
                "originalCollisionPayloadSHA256": original_medium["pathSHA256"],
                "repeatCollisionPayloadSHA256": repeat_summary["pathSHA256"],
                "payloadByteIdentical": payload_identical,
                "recordCountIdentical": (
                    repeat_summary["recordCount"] == original_medium["recordCount"]
                ),
                "terminalLedgerIdentical": ledger_identical,
                "originalTerminalCounts": original_medium["terminalCounts"],
                "repeatTerminalCounts": repeat_summary["terminalCounts"],
            }
        )
        repeat_ok = (
            repeat_proc.returncode == 0
            and strict_render_valid(
                repeat_summary,
                width=args.width,
                height=args.height,
                product=product,
            )
            and payload_identical
            and ledger_identical
            and product_unchanged(product)
            and product["metallibSHA256"] in repeat_proc.stdout
        )
    checks["medium_collision64_payload_and_terminal_ledger_are_bitwise_repeatable"] = (
        repeat_ok
    )
    details["mediumRenderRepeatability"] = repeatability
    details["strictRenderProcesses"] = render_records
    details["strictRenderSummaries"] = render_summaries

    convergence: dict[str, Any] = {"available": False}
    if all(name in raw_summaries for name, _ in levels):
        coarse_medium = compare_images(raw_summaries["coarse"], raw_summaries["medium"])
        medium_fine = compare_images(raw_summaries["medium"], raw_summaries["fine"])
        floor_fine = (
            compare_images(raw_summaries["fine"], raw_summaries["fineFloorH0005"])
            if "fineFloorH0005" in raw_summaries
            else None
        )
        monotone_contraction = medium_fine["nrmse"] <= (
            REFINEMENT_CONTRACTION_SLACK * coarse_medium["nrmse"]
        )
        declared_small_difference_plateau = (
            medium_fine["nrmse"]
            <= DECLARED_SMALL_DIFFERENCE_PLATEAU_NRMSE
            and coarse_medium["nrmse"]
            <= DECLARED_SMALL_DIFFERENCE_PLATEAU_NRMSE
        )
        absolute_converged = (
            medium_fine["nrmse"] <= FINE_MEDIUM_NRMSE_LIMIT
            and medium_fine["fluxRelativeDifference"] <= FINE_MEDIUM_FLUX_REL_LIMIT
            and medium_fine["maxRelativeDifference"] <= FINE_MEDIUM_MAX_REL_LIMIT
            and medium_fine["hitDisagreementFraction"]
            <= HIT_DISAGREEMENT_FRACTION_LIMIT
            and medium_fine["terminalDisagreementCount"] == 0
        )
        floor_absolute_bounded = bool(
            floor_fine is not None
            and floor_fine["nrmse"] <= FINE_MEDIUM_NRMSE_LIMIT
            and floor_fine["fluxRelativeDifference"] <= FINE_MEDIUM_FLUX_REL_LIMIT
            and floor_fine["maxRelativeDifference"] <= FINE_MEDIUM_MAX_REL_LIMIT
            and floor_fine["hitDisagreementFraction"]
            <= HIT_DISAGREEMENT_FRACTION_LIMIT
            and floor_fine["terminalDisagreementCount"] == 0
        )
        floor_monotone_gate_passed = bool(
            floor_fine is not None
            and floor_fine["nrmse"]
            <= REFINEMENT_CONTRACTION_SLACK * medium_fine["nrmse"]
        )
        floor_monotone_gate_relative_excess = (
            max(
                floor_fine["nrmse"]
                / max(
                    REFINEMENT_CONTRACTION_SLACK * medium_fine["nrmse"],
                    1.0e-300,
                )
                - 1.0,
                0.0,
            )
            if floor_fine is not None
            else None
        )
        floor_classification = (
            "fine-floor-monotone-contraction"
            if floor_monotone_gate_passed
            else "fine-floor-limited-bounded-stability"
        )
        floor_interpretation = (
            "the h/M=0.005 probe passes the declared 1.10 contraction gate "
            "with identical hit and terminal topology; it strengthens this "
            "fixture-level stability result but is not promoted as an "
            "asymptotic-order or external-physics claim"
            if floor_monotone_gate_passed
            else
            "the h/M=0.005 image remains bounded with identical hit and "
            "terminal topology but exceeds the 1.10 monotone gate; it is "
            "recorded, not hidden or promoted as a finer answer"
        )
        refinement_mode = (
            "monotone-contraction"
            if monotone_contraction
            else "declared-small-difference-plateau"
            if declared_small_difference_plateau
            else "not-converged"
        )
        convergence = {
            "available": True,
            "levels": {name: h for name, h in levels},
            "coarseToMedium": coarse_medium,
            "mediumToFine": medium_fine,
            "fineFloorLimitedBoundedStability": {
                "classification": floor_classification,
                "scoredFineHOverM": dict(levels)["fine"],
                "additionalFloorProbeHOverM": floor_fine_h,
                "fineToAdditionalFloorProbe": floor_fine,
                "absoluteImageGatesPass": floor_absolute_bounded,
                "monotoneContractionGatePassed": floor_monotone_gate_passed,
                "monotoneContractionGateRelativeExcess": (
                    floor_monotone_gate_relative_excess
                ),
                "strictObservedOrderClaimAllowed": False,
                "additionalFinestProbeClaimedBetter": False,
                "interpretation": floor_interpretation,
            },
            "thresholds": {
                "fineMediumNRMSE": FINE_MEDIUM_NRMSE_LIMIT,
                "fineMediumFluxRelative": FINE_MEDIUM_FLUX_REL_LIMIT,
                "fineMediumMaxRelative": FINE_MEDIUM_MAX_REL_LIMIT,
                "hitDisagreementFraction": HIT_DISAGREEMENT_FRACTION_LIMIT,
                "refinementContractionSlack": REFINEMENT_CONTRACTION_SLACK,
                "declaredSmallDifferencePlateauNRMSE": (
                    DECLARED_SMALL_DIFFERENCE_PLATEAU_NRMSE
                ),
                "terminalDisagreementCount": 0,
            },
            "observedMonotoneNRMSEContraction": monotone_contraction,
            "observedDeclaredSmallDifferencePlateau": (
                declared_small_difference_plateau
            ),
            "declaredPlateauInterpretation": (
                "monotone order is not established; both consecutive NRMSE values "
                "are only below the declared small-difference limit"
            ),
            "absoluteImageGatesPass": absolute_converged,
            "refinementVerdict": refinement_mode,
            "strictObservedOrderClaimAllowed": False,
        }
        checks["three_level_collision_inu_refinement_converges"] = (
            absolute_converged
            and (monotone_contraction or declared_small_difference_plateau)
        )
        checks["fine_floor_probe_is_complete_bounded_and_nonpromotional"] = (
            floor_absolute_bounded
            and floor_summary is not None
            and floor_summary["physicalTerminalCount"] == args.width * args.height
            and floor_summary["failureTerminalCount"] == 0
        )
    else:
        checks["three_level_collision_inu_refinement_converges"] = False
        checks["fine_floor_probe_is_complete_bounded_and_nonpromotional"] = False
    details["convergence"] = convergence

    fault_dir = out_dir / "fault_injection" / "inner_beta_invalid"
    fault_description = make_partial_failure_fixture(hot, fault_dir)
    fault_proc, fault_summary, fault_record = run_render_case(
        binary,
        fault_dir,
        out_dir / "fault_injection",
        "partial_commit_probe",
        width=args.width,
        height=args.height,
        max_steps=args.max_steps,
        h=0.01,
        timeout=args.render_timeout,
        additions=("--realism-debug", "ray-terminal"),
    )
    fault_ok = False
    fault_report: dict[str, Any] = {
        "fixture": fault_description,
        "process": fault_record,
        "summary": None,
    }
    if fault_summary is not None:
        fault_report["summary"] = clean_summary_for_report(fault_summary)
        invalid_indices = [
            index
            for index, status in enumerate(fault_summary["terminals"])
            if status == 4
        ]
        invalid_with_steps = [
            index
            for index in invalid_indices
            if fault_summary["acceptedSteps"][index] > 0.0
        ]
        baseline = raw_summaries.get("medium")
        invalid_baseline_signal = (
            sum(
                baseline["intensities"][index] > 0.0
                for index in invalid_indices
            )
            if baseline is not None
            else 0
        )
        fault_report["invalidRayAudit"] = {
            "invalidIndices": invalid_indices,
            "invalidWithAcceptedGeodesicSteps": invalid_with_steps,
            "invalidPixelsWithPositiveBaselineSignal": invalid_baseline_signal,
            "allInvalidRecordsHaveHitZero": all(
                fault_summary["hitMask"][index] == 0 for index in invalid_indices
            ),
            "note": (
                "v_disk.w is convergence telemetry for hit=0 terminal records; "
                "scalar I_nu is read from v_disk.w only when hit=1"
            ),
        }
        metadata = fault_summary["metadataPayload"]
        fault_ok = (
            fault_proc.returncode == 0
            and fault_summary["allFloatFieldsFinite"] is True
            and len(invalid_indices) > 0
            and len(invalid_with_steps) > 0
            and invalid_baseline_signal > 0
            and all(fault_summary["hitMask"][index] == 0 for index in invalid_indices)
            and fault_summary["failureTerminalHitCount"] == 0
            and metadata.get("rayTerminalLedgerComplete") is False
            and metadata.get("rayTerminalDiagnosticExemption")
            == "ray-terminal-debug-only"
            and metadata.get("grmhdCovariantTransferEnabled") is True
            and metadata.get("metalFunctionConstantCovariantGRMHDRT") == 1
            and "terminal-ledger diagnostic exemption=ray-terminal-debug-only"
            in fault_proc.stderr
        )
    checks["device_failure_never_commits_partial_radiative_hit"] = fault_ok
    details["partialCommitFaultInjection"] = fault_report

    source_after = git_snapshot(out_dir, "after")
    details["sourceAfter"] = source_after
    checks["validated_source_set_did_not_change_during_run"] = (
        source_before["sourceAggregateSHA256"] == source_after["sourceAggregateSHA256"]
    )
    checks["product_pair_immutable_during_run"] = product_unchanged(product)

    manifest_payload = artifact_manifest(out_dir, product)
    manifest_path = out_dir / "artifact_manifest.json"
    manifest_path.write_text(
        json.dumps(manifest_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    manifest_sha = sha256_file(manifest_path)
    checks["artifact_manifest_written_and_nonempty"] = (
        manifest_payload["artifactCount"] > 0 and len(manifest_sha) == 64
    )

    passed = all(checks.values())
    report = {
        "schema": "rt-covariant-grmhd-production-validation-v1",
        "status": "PASS-SCOPED" if passed else "FAIL-RUN",
        "startedUTC": started_utc,
        "completedUTC": utc_now(),
        "host": {
            "platform": platform.platform(),
            "python": sys.version,
            "machine": platform.machine(),
        },
        "scope": (
            "RT-COV-1b nonzero-Kerr, calibrated exact-vector, single-frequency, "
            "unpolarized scalar Stokes-I production renderer with zero incident boundary"
        ),
        "fixtureClassification": fixtures["sourceKind"],
        "productionRenderActivated": all(
            checks.get(f"strict_render_{name}_complete_finite_and_nonzero", False)
            for name, _ in levels
        ),
        "scientificPromotion": False,
        "absoluteFluxClaimAllowed": False,
        "externalEvolvedSnapshotEquality": False,
        "strictObservedOrderClaimAllowed": False,
        "additionalFinestProbeClaimedBetter": False,
        "scoredInitialStepRangeHOverM": [h for _, h in levels],
        "additionalFloorProbeHOverM": floor_fine_h,
        "validationThresholds": {
            "minimumSignalPixelCount": MIN_SIGNAL_PIXEL_COUNT,
            "minimumSignalPixelFraction": MIN_SIGNAL_PIXEL_FRACTION,
            "brightnessTemperatureMaximumRelativeError": (
                BRIGHTNESS_TEMPERATURE_MAX_RELATIVE_ERROR
            ),
            "brightnessTemperatureOracleFrequencyHz": NU_OBS_HZ,
            "fineMediumNRMSE": FINE_MEDIUM_NRMSE_LIMIT,
            "fineMediumFluxRelative": FINE_MEDIUM_FLUX_REL_LIMIT,
            "fineMediumMaxRelative": FINE_MEDIUM_MAX_REL_LIMIT,
            "hitDisagreementFraction": HIT_DISAGREEMENT_FRACTION_LIMIT,
            "refinementContractionSlack": REFINEMENT_CONTRACTION_SLACK,
            "declaredSmallDifferencePlateauNRMSE": (
                DECLARED_SMALL_DIFFERENCE_PLATEAU_NRMSE
            ),
        },
        "promotionBlockers": [
            "the production fixture is synthetic and unevolved",
            "no common evolved nonzero-spin snapshot has been image-matched to IPOLE or Blacklight",
            "polarization and Faraday transport are outside scalar Stokes-I v1",
            "Schwarzschild, slow-light, and moving-observer GRMHD transfer are outside RT-COV-1b",
            "zero incident radiance is enforced; a physical background boundary is not transported",
            "absolute observer-spectrum/flux calibration remains unpromoted",
        ],
        "checks": checks,
        "details": details,
        "artifactManifest": str(manifest_path),
        "artifactManifestSHA256": manifest_sha,
    }
    report = json_ready(report)
    report_path = out_dir / "rt_covariant_grmhd_production_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    report_sha = sha256_file(report_path)
    report_sha_path = out_dir / "rt_covariant_grmhd_production_report.sha256"
    report_sha_path.write_text(f"{report_sha}  {report_path.name}\n", encoding="utf-8")
    final_manifest = {
        "schema": "rt-covariant-grmhd-production-final-manifest-v1",
        "status": report["status"],
        "report": str(report_path),
        "reportSHA256": report_sha,
        "artifactManifest": str(manifest_path),
        "artifactManifestSHA256": manifest_sha,
        "binarySHA256": product["binarySHA256"],
        "metallibSHA256": product["metallibSHA256"],
        "productPairManifestSHA256": product["manifestSHA256"],
        "scientificPromotion": False,
        "absoluteFluxClaimAllowed": False,
    }
    final_manifest_path = out_dir / "final_manifest.json"
    final_manifest_path.write_text(
        json.dumps(final_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    final_manifest_sha = sha256_file(final_manifest_path)
    (out_dir / "final_manifest.sha256").write_text(
        f"{final_manifest_sha}  {final_manifest_path.name}\n", encoding="utf-8"
    )

    if not args.quiet:
        print(f"RT-COV-1b production validation: {report['status']}")
        for name, ok in checks.items():
            print(f"  {'PASS' if ok else 'FAIL'} {name}")
        print(f"report: {report_path}")
        print(f"report sha256: {report_sha}")
        print(f"artifact manifest sha256: {manifest_sha}")
        print(f"final manifest sha256: {final_manifest_sha}")
    return 0 if passed else 1


if __name__ == "__main__":
    try:
        if len(sys.argv) == 6 and sys.argv[1] == "--_fixture-worker":
            raise SystemExit(
                fixture_worker(
                    Path(sys.argv[2]).expanduser().resolve(),
                    sys.argv[3] == "1",
                    sys.argv[4] == "1",
                    sys.argv[5] == "1",
                )
            )
        raise SystemExit(main())
    except ValidationError as exc:
        print(f"RT-COV-1b production validation error: {exc}", file=sys.stderr)
        raise SystemExit(2)
