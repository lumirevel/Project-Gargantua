#!/usr/bin/env python3
"""Compare profile-7 cached playback with an authoritative full retrace.

The fixture is an axisymmetric, radiative-T_eff-certified shearing-box stack.
It deliberately provides no disk-wide phase or morphology.  The validator
launches one warm renderer, renders the same phase once through the fixed-
transport source refresh and once through a forced geodesic retrace, then
compares pre-interpreter float32 radiance, CollisionInfo64 source/non-source
lanes, and the complete terminal ledger.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    import h5py  # noqa: F401
    import numpy as np
except (ImportError, ModuleNotFoundError):
    candidates = (
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        "/opt/homebrew/bin/python3",
        "/usr/local/bin/python3",
    )
    for candidate in candidates:
        if not candidate or Path(candidate).resolve() == Path(sys.executable).resolve():
            continue
        if subprocess.run(
            [candidate, "-c", "import h5py, numpy"], capture_output=True
        ).returncode == 0:
            os.execv(candidate, [candidate, __file__, *sys.argv[1:]])
    raise


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_mri_radiative_teff_playback import (  # noqa: E402
    ServeClient,
    atlas_stack_evidence,
    prepare_stack,
    read_linear32,
    sha256,
    source_is_axisymmetric,
    write_snapshot,
)

sys.path.insert(0, str(ROOT / "Blackhole/scripts"))
from build_shearing_box_atlas_stack import validate_stack_manifest  # noqa: E402


PIPELINE = ROOT / "Blackhole/run_pipeline.sh"
PROFILE = "mri-shearing-box-data-v1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--derived-data",
        default=os.environ.get(
            "BH_DERIVED_DATA_PATH",
            "/private/tmp/BlackholeDD_mri_transport_cache_release",
        ),
    )
    parser.add_argument(
        "--configuration",
        choices=("Release", "PreviewRelease"),
        default=os.environ.get("BH_BUILD_CONFIGURATION", "Release"),
    )
    parser.add_argument(
        "--out-dir", default="/private/tmp/bh_mri_transport_cache"
    )
    parser.add_argument("--width", type=int, default=128)
    parser.add_argument("--height", type=int, default=72)
    parser.add_argument("--atlas-width", type=int, default=48)
    parser.add_argument("--atlas-height", type=int, default=24)
    parser.add_argument("--phase", type=float, default=0.5)
    parser.add_argument("--max-raw-nrmse", type=float, default=2.0e-4)
    parser.add_argument("--max-cache-seconds", type=float, default=0.20)
    parser.add_argument(
        "--contract-only",
        action="store_true",
        help="validate atlas/cache source contracts without starting a renderer",
    )
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def has_pair(argv: list[str], flag: str, value: str) -> bool:
    return any(
        argv[index:index + 2] == [flag, value]
        for index in range(len(argv) - 1)
    )


def terminal_ledger(metadata: dict[str, Any]) -> dict[str, int]:
    names = (
        "unset",
        "diskHit",
        "horizonCapture",
        "outerEscape",
        "invalidState",
        "stepLimit",
        "adaptiveRejectLimit",
    )
    raw = metadata.get("rayTerminalCounts")
    if not isinstance(raw, dict):
        raise ValueError("metadata is missing rayTerminalCounts")
    result = {name: int(raw.get(name, 0)) for name in names}
    result["unknown"] = sum(
        int(value) for name, value in raw.items() if name not in set(names)
    )
    result["total"] = sum(result[name] for name in (*names, "unknown"))
    result["accepted"] = (
        result["diskHit"]
        + result["horizonCapture"]
        + result["outerEscape"]
    )
    return result


def load_collision(
    path: Path,
) -> tuple[np.ndarray, dict[str, Any], np.ndarray, dict[str, int]]:
    metadata = json.loads(
        Path(str(path) + ".json").read_text(encoding="utf-8")
    )
    stride = int(metadata["collisionStride"])
    if stride != 64:
        raise ValueError(f"transport cache requires CollisionInfo64, got {stride}")
    payload = np.fromfile(path, dtype=np.uint8)
    if payload.size == 0 or payload.size % stride:
        raise ValueError("collision payload has an invalid byte count")
    records = payload.reshape(-1, stride)
    status = records[:, 12:16].copy().view("<u4").reshape(-1)
    return records, metadata, status, terminal_ledger(metadata)


def source_lane_metrics(
    cached: np.ndarray, retraced: np.ndarray
) -> dict[str, float | int | bool]:
    if cached.shape != retraced.shape:
        return {
            "sameShape": False,
            "nonSourceByteMismatches": -1,
            "maxTemperatureRelativeError": math.inf,
            "maxActivityAbsoluteError": math.inf,
        }

    # CollisionInfo64 layout: T is bytes 8..11, noise is 48..51. Every other
    # byte encodes transport, terminal state, kinematics, or hit coordinates
    # and must remain exactly equal.
    non_source = np.r_[0:8, 12:48, 52:64]
    non_source_mismatches = int(
        np.count_nonzero(cached[:, non_source] != retraced[:, non_source])
    )
    cached_t = cached[:, 8:12].copy().view("<f4").reshape(-1).astype(np.float64)
    retraced_t = retraced[:, 8:12].copy().view("<f4").reshape(-1).astype(np.float64)
    cached_activity = (
        cached[:, 48:52].copy().view("<f4").reshape(-1).astype(np.float64)
    )
    retraced_activity = (
        retraced[:, 48:52].copy().view("<f4").reshape(-1).astype(np.float64)
    )
    status = cached[:, 12:16].copy().view("<u4").reshape(-1)
    non_hit = status != 1
    source_bytes = np.r_[8:12, 48:52]
    non_hit_source_byte_mismatches = int(
        np.count_nonzero(
            cached[non_hit][:, source_bytes]
            != retraced[non_hit][:, source_bytes]
        )
    )
    finite = bool(
        np.all(np.isfinite(cached_t))
        and np.all(np.isfinite(retraced_t))
        and np.all(np.isfinite(cached_activity))
        and np.all(np.isfinite(retraced_activity))
    )
    t_scale = np.maximum(np.maximum(np.abs(cached_t), np.abs(retraced_t)), 1.0)
    return {
        "sameShape": True,
        "nonSourceByteMismatches": non_source_mismatches,
        "diskHitCount": int(np.count_nonzero(status == 1)),
        "nonHitSourceByteMismatches": non_hit_source_byte_mismatches,
        "sourceFinite": finite,
        "maxTemperatureRelativeError": float(
            np.max(np.abs(cached_t - retraced_t) / t_scale)
        ),
        "maxActivityAbsoluteError": float(
            np.max(np.abs(cached_activity - retraced_activity))
        ),
    }


def raw_nrmse(reference: np.ndarray, candidate: np.ndarray) -> float:
    scale = max(float(np.sqrt(np.mean(reference * reference))), 1.0e-30)
    return float(np.sqrt(np.mean((candidate - reference) ** 2))) / scale


def raw_metrics(
    reference: np.ndarray, candidate: np.ndarray
) -> dict[str, float | bool]:
    peak = max(float(np.max(np.abs(reference))), 1.0e-30)
    reference_integral = float(np.sum(np.maximum(reference, 0.0)))
    candidate_integral = float(np.sum(np.maximum(candidate, 0.0)))
    return {
        "finite": bool(
            np.all(np.isfinite(reference)) and np.all(np.isfinite(candidate))
        ),
        "nonnegative": bool(
            np.min(reference) >= 0.0 and np.min(candidate) >= 0.0
        ),
        "nrmse": raw_nrmse(reference, candidate),
        "integratedRadianceRelativeError": abs(
            candidate_integral - reference_integral
        )
        / max(abs(reference_integral), 1.0e-30),
        "peakNormalizedMaxAbsoluteError": float(
            np.max(np.abs(candidate - reference))
        )
        / peak,
    }


def artifact(path: Path) -> dict[str, Any]:
    return {
        "path": str(path),
        "exists": path.is_file(),
        "byteCount": path.stat().st_size if path.is_file() else None,
        "sha256": sha256(path) if path.is_file() else None,
    }


def make_temporal_addressing_control(
    manifest_path: Path, target: Path
) -> Path:
    """Derive a disclosed loader/transport control, never MRI evidence.

    Certified external builders currently emit axisymmetric one-point T_eff.
    Vary one frame-wide x-channel level over time to exercise temporal
    interpolation without violating axisymmetric-local-moments-v1. y/z/w
    remain byte-identical to the certified stack and all source/hash bindings
    are rebound.
    """
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(manifest_path.parent, target)
    control_manifest_path = target / "manifest.json"
    manifest = json.loads(control_manifest_path.read_text(encoding="utf-8"))
    frame_count = max(len(manifest["frames"]), 1)
    for frame_index, entry in enumerate(manifest["frames"]):
        atlas = target / str(entry["path"])
        sidecar = target / str(entry["sidecarPath"])
        metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        height = int(metadata["height"])
        width = int(metadata["width"])
        values = np.fromfile(atlas, dtype="<f4").reshape(height, width, 4)
        phase = frame_index / max(frame_count - 1, 1)
        level = np.float32(np.clip(0.82 + 0.36 * phase, 0.70, 1.45))
        values[..., 0] = level
        values.astype("<f4", copy=False).tofile(atlas)
        atlas_hash = sha256(atlas)
        metadata["atlasSHA256"] = atlas_hash
        metadata["validationFixture"] = {
            "kind": "bounded-axisymmetric-temporal-addressing-control",
            "builderOutput": False,
            "scientificEvidence": False,
            "modifiedChannel": "temperature_multiplier",
            "unchangedChannels": [
                "activity",
                "vr_perturbation",
                "vphi_scale",
            ],
        }
        metadata["mapping"]["temperatureSpatialMapping"] = (
            "synthetic frame-wide constant temporal addressing control; "
            "not builder output and not MRI evidence"
        )
        sidecar.write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        entry["atlasSHA256"] = atlas_hash
        entry["metadataSHA256"] = sha256(sidecar)
    manifest["scientificPromotion"] = False
    manifest["validationFixture"] = {
        "kind": "bounded-axisymmetric-temporal-addressing-control",
        "builderOutput": False,
        "scientificEvidence": False,
        "purpose": "cached-source versus full-retrace equivalence only",
    }
    control_manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    validate_stack_manifest(control_manifest_path, minimum_frames=2)
    return control_manifest_path


def make_spatial_x_rejection_mutant(manifest_path: Path, target: Path) -> Path:
    """Rehash a one-texel x mutation; the axisymmetric validator must reject it."""
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(manifest_path.parent, target)
    mutant_manifest_path = target / "manifest.json"
    manifest = json.loads(mutant_manifest_path.read_text(encoding="utf-8"))
    entry = manifest["frames"][0]
    atlas = target / str(entry["path"])
    sidecar = target / str(entry["sidecarPath"])
    metadata = json.loads(sidecar.read_text(encoding="utf-8"))
    height = int(metadata["height"])
    width = int(metadata["width"])
    values = np.fromfile(atlas, dtype="<f4").reshape(height, width, 4)
    values[0, 0, 0] = np.float32(min(float(values[0, 0, 0]) + 0.05, 1.75))
    values.astype("<f4", copy=False).tofile(atlas)
    atlas_hash = sha256(atlas)
    metadata["atlasSHA256"] = atlas_hash
    metadata["validationFixture"] = {
        "kind": "forbidden-spatial-temperature-phase-mutant",
        "expected": "axisymmetric-local-moments-v1 rejection",
    }
    sidecar.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    entry["atlasSHA256"] = atlas_hash
    entry["metadataSHA256"] = sha256(sidecar)
    mutant_manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return mutant_manifest_path


def main() -> None:
    args = parse_args()
    if min(args.width, args.height, args.atlas_width, args.atlas_height) <= 0:
        raise SystemExit("all dimensions must be positive")
    if not math.isfinite(args.phase):
        raise SystemExit("--phase must be finite")

    out_dir = Path(args.out_dir).expanduser().resolve()
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    cache_root = out_dir / "cache"
    source_dir = out_dir / "radiative_hdf5"
    source_dir.mkdir()

    sources: list[Path] = []
    for index, (orbit, teff) in enumerate(
        zip((20.0, 21.0, 22.0), (4.5e6, 6.0e6, 7.5e6))
    ):
        source = source_dir / f"radiative_{index:02d}.h5"
        write_snapshot(
            source,
            orbit=orbit,
            teff_kelvin=teff,
            series="mri-transport-cache-radiative-v1",
            stress_scale=0.70 + 0.04 * index,
            certify_teff=True,
        )
        sources.append(source)

    failures: list[str] = []
    preparation, prepared_payload = prepare_stack(
        sources[1], cache_root, args.atlas_width, args.atlas_height
    )
    manifest = Path(str(prepared_payload.get("manifest", "")))
    stack: dict[str, Any] = {}
    if preparation.returncode != 0 or not manifest.is_file():
        failures.append(
            "certified radiative atlas preparation failed: "
            + (preparation.stdout + preparation.stderr)[-2000:]
        )
    else:
        try:
            stack = atlas_stack_evidence(manifest)
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            failures.append(f"prepared atlas stack is invalid: {error}")
    if not all(source_is_axisymmetric(path) for path in sources):
        failures.append("validator fixture unexpectedly contains spatial morphology")

    control_manifest = Path()
    if stack:
        try:
            control_manifest = make_temporal_addressing_control(
                manifest, out_dir / "transport_addressing_control"
            )
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            failures.append(f"failed to create transport-addressing control: {error}")

    output = out_dir / "mri_transport.ppm"
    collisions = out_dir / "mri_transport_collisions.bin"
    audit_linear = out_dir / "mri_transport_audit.linear32f32"
    command_file = out_dir / "renderer.cmd"
    control_payload = (
        validate_stack_manifest(control_manifest, minimum_frames=2)
        if control_manifest.is_file()
        else {}
    )
    first_frame = (
        control_manifest.parent / str(control_payload["frames"][0]["path"])
        if control_payload.get("frames")
        else Path()
    )
    spatial_x_mutant_rejected = False
    if control_manifest.is_file():
        try:
            mutant = make_spatial_x_rejection_mutant(
                control_manifest, out_dir / "forbidden_spatial_x_mutant"
            )
            validate_stack_manifest(mutant, minimum_frames=2)
        except ValueError:
            spatial_x_mutant_rejected = True
        except (OSError, KeyError, json.JSONDecodeError) as error:
            failures.append(f"failed to create spatial-x rejection mutant: {error}")
    if args.contract_only:
        checks = {
            "radiativeFixtureAxisymmetric": all(
                source_is_axisymmetric(path) for path in sources
            ),
            "preparedStackValid": bool(stack),
            "constantXTemporalControlAccepted": bool(control_payload),
            "axisymmetricMappingRejectsSpatialTemperaturePhase":
                spatial_x_mutant_rejected,
        }
        failures.extend(name for name, passed in checks.items() if not passed)
        report = {
            "schemaVersion": 1,
            "verdict": "pass" if not failures else "fail",
            "mode": "contract-only-no-renderer",
            "checks": checks,
            "failures": failures,
            "manifest": str(manifest),
            "temporalControlManifest": str(control_manifest),
        }
        report_path = out_dir / "mri_transport_cache_contract_validation.json"
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        print(f"report={report_path}")
        if failures:
            raise SystemExit(1)
        return
    pipeline_command = [
        str(PIPELINE),
        "--source-model", "mri-shearing-box-disk-v1",
        "--disk-atlas", str(first_frame),
        "--disk-atlas-stack", str(control_manifest),
        "--disk-time", "0.0",
        "--quality", "preview",
        "--width", str(args.width),
        "--height", str(args.height),
        "--ssaa", "1",
        "--maxSteps", "1600",
        "--h", "0.02",
        "--metric", "kerr",
        "--spin", "0.6",
        "--camX", "0",
        "--camY", "-18.0",
        "--camZ", "5.54",
        "--fov", "58",
        "--roll", "0",
        "--presentation", "eye",
        "--camera-model", "eye",
        "--realism-profile", PROFILE,
        "--look", "realistic",
        "--eye-photometric", "auto",
        "--collisions-out", str(collisions),
        "--output", str(output),
    ]
    if args.no_build:
        pipeline_command.append("--no-build")

    environment = os.environ.copy()
    derived_data = Path(args.derived_data).expanduser().resolve()
    environment["BH_DERIVED_DATA_PATH"] = str(derived_data)
    environment["BH_BUILD_CONFIGURATION"] = args.configuration
    environment["BH_CACHE_ROOT"] = str(cache_root)
    environment["BH_PRINT_CMD"] = str(command_file)
    environment["BH_ETA_RELAY"] = "none"
    if args.configuration == "PreviewRelease":
        environment["BH_ALLOW_PREVIEW_FAST_MATH"] = "1"
    else:
        environment.pop("BH_ALLOW_PREVIEW_FAST_MATH", None)

    prepared = subprocess.run(
        pipeline_command,
        cwd=ROOT,
        env=environment,
        text=True,
        capture_output=True,
    )
    argv = (
        [
            line
            for line in command_file.read_text(encoding="utf-8").splitlines()
            if line
        ]
        if command_file.is_file()
        else []
    )
    expected_binary = (
        derived_data / "Build/Products" / args.configuration / "Blackhole"
    )
    command_contract = (
        prepared.returncode == 0
        and len(argv) >= 2
        and Path(argv[0]).resolve() == expected_binary
        and has_pair(argv, "--realism-profile", PROFILE)
        and has_pair(argv, "--disk-atlas-stack", str(control_manifest))
        and not any(value in argv for value in ("--hdr-out", "--scientific-master-out"))
    )
    if not command_contract:
        failures.append(
            "renderer command did not select the profile-7 CollisionInfo64 path: "
            + (prepared.stdout + prepared.stderr)[-2000:]
        )

    cached_raw_path = out_dir / "cached.linear32f32"
    retraced_raw_path = out_dir / "retraced.linear32f32"
    initial_raw_path = out_dir / "initial.linear32f32"
    disabled_raw_path = out_dir / "disabled_cache.linear32f32"
    cached_collision_path = out_dir / "cached.collisions.bin"
    retraced_collision_path = out_dir / "retraced.collisions.bin"
    cached_ppm_path = out_dir / "cached.ppm"
    retraced_ppm_path = out_dir / "retraced.ppm"
    initial_signal = ""
    invalid_time_signal = ""
    cached_signal = ""
    retraced_signal = ""
    disabled_signal = ""
    cache_seconds = math.inf
    retrace_seconds = math.inf
    renderer_tail: list[str] = []

    if not failures:
        client_environment = environment.copy()
        client_environment["BH_MRI_TRANSPORT_AUDIT_LINEAR_OUT"] = str(
            audit_linear
        )
        client_environment.pop("BH_MRI_DISABLE_TRANSPORT_CACHE", None)
        client: ServeClient | None = None
        try:
            client = ServeClient(argv, client_environment)
            client.wait_prefix("SERVE_READY", 180.0)
            initial_signal = client.wait_prefix("SERVE_FRAME 0", 180.0)
            shutil.copyfile(audit_linear, initial_raw_path)

            # A non-finite interpolation request must fail before changing the
            # warm atlas or composing/acknowledging a frame.  This is the
            # fail-closed control for the renderer's atlas update path.
            assert client.process.stdin is not None
            initial_audit_hash = sha256(audit_linear)
            client.process.stdin.write("time nan 99\n")
            client.process.stdin.flush()
            invalid_deadline = time.monotonic() + 10.0
            while not invalid_time_signal:
                remaining = invalid_deadline - time.monotonic()
                if remaining <= 0.0:
                    raise TimeoutError(
                        "non-finite MRI time produced no fail-closed response"
                    )
                signal = client._line(remaining)
                if signal.startswith("SERVE_FRAME 99"):
                    raise RuntimeError(
                        "non-finite MRI time incorrectly acknowledged a frame"
                    )
                if signal.startswith("SERVE_ERROR 99 atlas "):
                    invalid_time_signal = signal
            if sha256(audit_linear) != initial_audit_hash:
                raise RuntimeError(
                    "rejected MRI time changed the pre-interpreter frame"
                )

            cache_seconds, cached_signal = client.request(
                f"time {args.phase:.9g} 1", 1, timeout=60.0
            )
            if not cached_signal.endswith("cache-hit"):
                raise RuntimeError(
                    f"cache request did not use cached transport: {cached_signal}"
                )
            for source, target in (
                (audit_linear, cached_raw_path),
                (collisions, cached_collision_path),
                (output, cached_ppm_path),
                (Path(str(collisions) + ".json"),
                 Path(str(cached_collision_path) + ".json")),
            ):
                shutil.copyfile(source, target)

            retrace_seconds, retraced_signal = client.request(
                f"time-retrace {args.phase:.9g} 2", 2, timeout=180.0
            )
            if not retraced_signal.endswith("forced-full-retrace"):
                raise RuntimeError(
                    "forced retrace request used an ambiguous route: "
                    + retraced_signal
                )
            for source, target in (
                (audit_linear, retraced_raw_path),
                (collisions, retraced_collision_path),
                (output, retraced_ppm_path),
                (Path(str(collisions) + ".json"),
                 Path(str(retraced_collision_path) + ".json")),
            ):
                shutil.copyfile(source, target)
            renderer_tail = client.tail[-80:]
        except (OSError, RuntimeError, TimeoutError, ValueError) as error:
            failures.append(f"warm transport comparison failed: {error}")
            if client is not None:
                renderer_tail = client.tail[-80:]
        finally:
            if client is not None:
                client.close()

    if not failures:
        disabled_environment = environment.copy()
        disabled_environment["BH_MRI_TRANSPORT_AUDIT_LINEAR_OUT"] = str(
            audit_linear
        )
        disabled_environment["BH_MRI_DISABLE_TRANSPORT_CACHE"] = "1"
        disabled_client: ServeClient | None = None
        try:
            disabled_client = ServeClient(argv, disabled_environment)
            disabled_client.wait_prefix("SERVE_READY", 180.0)
            disabled_client.wait_prefix("SERVE_FRAME 0", 180.0)
            _, disabled_signal = disabled_client.request(
                f"time {args.phase:.9g} 3", 3, timeout=180.0
            )
            if not disabled_signal.endswith("disabled-full-retrace"):
                raise RuntimeError(
                    "disabled cache did not fail closed to a full retrace: "
                    + disabled_signal
                )
            shutil.copyfile(audit_linear, disabled_raw_path)
            renderer_tail.extend(disabled_client.tail[-30:])
        except (OSError, RuntimeError, TimeoutError, ValueError) as error:
            failures.append(f"disabled-cache fallback comparison failed: {error}")
        finally:
            if disabled_client is not None:
                disabled_client.close()

    raw_error = math.inf
    raw_equivalence: dict[str, Any] = {}
    fallback_raw_equivalence: dict[str, Any] = {}
    initial_to_cached_nrmse = 0.0
    collision_metrics: dict[str, Any] = {}
    cached_ledger: dict[str, int] = {}
    retraced_ledger: dict[str, int] = {}
    cached_metadata: dict[str, Any] = {}
    retraced_metadata: dict[str, Any] = {}
    terminal_map_equal = False
    mutation_controls: dict[str, bool] = {}
    if not failures:
        try:
            cached_raw = read_linear32(
                cached_raw_path, args.width, args.height
            )
            retraced_raw = read_linear32(
                retraced_raw_path, args.width, args.height
            )
            initial_raw = read_linear32(
                initial_raw_path, args.width, args.height
            )
            disabled_raw = read_linear32(
                disabled_raw_path, args.width, args.height
            )
            raw_equivalence = raw_metrics(retraced_raw, cached_raw)
            fallback_raw_equivalence = raw_metrics(
                retraced_raw, disabled_raw
            )
            raw_error = float(raw_equivalence["nrmse"])
            initial_to_cached_nrmse = raw_nrmse(initial_raw, cached_raw)
            (
                cached_records,
                cached_metadata,
                cached_status,
                cached_ledger,
            ) = load_collision(cached_collision_path)
            (
                retraced_records,
                retraced_metadata,
                retraced_status,
                retraced_ledger,
            ) = load_collision(retraced_collision_path)
            terminal_map_equal = bool(
                np.array_equal(cached_status, retraced_status)
            )
            collision_metrics = source_lane_metrics(
                cached_records, retraced_records
            )

            mutated_terminal = cached_status.copy()
            mutated_terminal[0] ^= np.uint32(1)
            mutated_non_source = cached_records.copy()
            mutated_non_source[0, 4] ^= np.uint8(1)
            mutated_raw = cached_raw.copy()
            active_index = np.unravel_index(
                int(np.argmax(np.abs(mutated_raw))), mutated_raw.shape
            )
            active_peak = max(float(np.max(np.abs(mutated_raw))), 1.0e-30)
            mutated_raw[active_index] += 1.0e-3 * active_peak
            mutation_controls = {
                "terminalMutationDetected": not np.array_equal(
                    mutated_terminal, retraced_status
                ),
                "nonSourceByteMutationDetected": (
                    source_lane_metrics(
                        mutated_non_source, retraced_records
                    ).get("nonSourceByteMismatches", 0)
                    > 0
                ),
                "rawActivePixelMutationDetected": (
                    float(
                        raw_metrics(retraced_raw, mutated_raw)[
                            "peakNormalizedMaxAbsoluteError"
                        ]
                    )
                    > 5.0e-4
                ),
            }
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as error:
            failures.append(f"comparison artifacts are invalid: {error}")

    checks = {
        "radiativeFixtureAxisymmetric": all(
            source_is_axisymmetric(path) for path in sources
        ),
        "stackSchemaV3": stack.get("schemaVersion") == 3,
        "stackHasCertifiedTeff": (
            stack.get("radiativePhotosphere") is True
            and stack.get("temperatureIsTeff") is True
        ),
        "stackProvidesNoGlobalMorphology": (
            stack.get("globalMorphologyProvided") is False
            and stack.get("spatiallyConstantAtlases") is True
            and stack.get("mappingsFailClosed") is True
        ),
        "axisymmetricMappingRejectsSpatialTemperaturePhase": spatial_x_mutant_rejected,
        "rendererCommandUsesCollisionInfo64Profile7": command_contract,
        "artifactByteCountsMatchABI": (
            cached_raw_path.is_file()
            and retraced_raw_path.is_file()
            and cached_collision_path.is_file()
            and retraced_collision_path.is_file()
            and cached_raw_path.stat().st_size
            == args.width * args.height * 16
            and retraced_raw_path.stat().st_size
            == args.width * args.height * 16
            and cached_collision_path.stat().st_size
            == args.width * args.height * 64
            and retraced_collision_path.stat().st_size
            == args.width * args.height * 64
        ),
        "cacheRouteProven": cached_signal.endswith("cache-hit"),
        "invalidAtlasTimeFailsClosedBeforeCompose": (
            invalid_time_signal.startswith("SERVE_ERROR 99 atlas ")
        ),
        "forcedRetraceRouteProven": retraced_signal.endswith(
            "forced-full-retrace"
        ),
        "rawLinearFiniteAndEquivalent": (
            raw_equivalence.get("finite") is True
            and raw_equivalence.get("nonnegative") is True
            and math.isfinite(raw_error)
            and raw_error <= args.max_raw_nrmse
            and float(
                raw_equivalence.get(
                    "integratedRadianceRelativeError", math.inf
                )
            )
            <= 2.0e-4
            and float(
                raw_equivalence.get(
                    "peakNormalizedMaxAbsoluteError", math.inf
                )
            )
            <= 5.0e-4
        ),
        "cachedSourceIsNotStale": initial_to_cached_nrmse > 1.0e-6,
        "disabledCacheFailsClosedToEquivalentRetrace": (
            disabled_signal.endswith("disabled-full-retrace")
            and fallback_raw_equivalence.get("finite") is True
            and float(fallback_raw_equivalence.get("nrmse", math.inf))
            <= args.max_raw_nrmse
            and float(
                fallback_raw_equivalence.get(
                    "peakNormalizedMaxAbsoluteError", math.inf
                )
            )
            <= 5.0e-4
        ),
        "terminalMapExact": terminal_map_equal,
        "terminalLedgerExact": cached_ledger == retraced_ledger,
        "terminalLedgerComplete": (
            bool(cached_ledger)
            and cached_ledger.get("accepted") == cached_ledger.get("total")
            and cached_ledger.get("total") == args.width * args.height
            and all(
                cached_ledger.get(name, -1) == 0
                for name in (
                    "unset",
                    "invalidState",
                    "stepLimit",
                    "adaptiveRejectLimit",
                    "unknown",
                )
            )
            and cached_metadata.get("rayTerminalLedgerComplete") is True
            and retraced_metadata.get("rayTerminalLedgerComplete") is True
            and int(cached_metadata.get("rayTerminalConsistencyFailures", -1))
            == 0
            and int(
                retraced_metadata.get("rayTerminalConsistencyFailures", -1)
            )
            == 0
            and cached_metadata.get("rayTerminalDiagnosticExemption") == "none"
            and retraced_metadata.get("rayTerminalDiagnosticExemption") == "none"
        ),
        "metalMathModeMatchesConfiguration": (
            cached_metadata.get("metalMathMode")
            == (
                "safe-precise"
                if args.configuration == "Release"
                else "fast-preview-non-scientific"
            )
            and retraced_metadata.get("metalMathMode")
            == cached_metadata.get("metalMathMode")
        ),
        "nonSourceCollisionLanesBitwiseExact": (
            collision_metrics.get("nonSourceByteMismatches") == 0
        ),
        "sourceCollisionLanesEquivalent": (
            collision_metrics.get("sourceFinite") is True
            and int(collision_metrics.get("diskHitCount", 0)) > 0
            and collision_metrics.get("nonHitSourceByteMismatches") == 0
            and float(
                collision_metrics.get(
                    "maxTemperatureRelativeError", math.inf
                )
            )
            <= 3.0e-5
            and float(
                collision_metrics.get(
                    "maxActivityAbsoluteError", math.inf
                )
            )
            <= 2.0e-5
        ),
        "cacheMeetsInteractiveBudget": (
            math.isfinite(cache_seconds)
            and cache_seconds <= args.max_cache_seconds
        ),
        "cacheFasterThanRetrace": (
            math.isfinite(cache_seconds)
            and math.isfinite(retrace_seconds)
            and cache_seconds < retrace_seconds
        ),
        "validatorMutationControls": (
            bool(mutation_controls)
            and all(mutation_controls.values())
        ),
    }
    failures.extend(name for name, passed in checks.items() if not passed)

    report = {
        "schemaVersion": 1,
        "verdict": "pass" if not failures else "fail",
        "configuration": args.configuration,
        "fixture": {
            "sources": [artifact(path) for path in sources],
            "manifest": str(manifest),
            "stackEvidence": stack,
            "transportAddressingControl": {
                "manifest": str(control_manifest),
                "builderOutput": False,
                "scientificEvidence": False,
            },
            "spatialTemperatureMutantRejected": spatial_x_mutant_rejected,
        },
        "routes": {
            "initial": initial_signal,
            "invalidAtlasTime": invalid_time_signal,
            "cached": cached_signal,
            "forcedRetrace": retraced_signal,
            "disabledCache": disabled_signal,
        },
        "latencySeconds": {
            "cached": cache_seconds,
            "forcedRetrace": retrace_seconds,
            "speedup": (
                retrace_seconds / cache_seconds
                if cache_seconds > 0.0
                and math.isfinite(cache_seconds)
                and math.isfinite(retrace_seconds)
                else None
            ),
        },
        "rawLinearNRMSE": raw_error,
        "rawLinearEquivalence": raw_equivalence,
        "disabledCacheRawEquivalence": fallback_raw_equivalence,
        "initialToCachedRawLinearNRMSE": initial_to_cached_nrmse,
        "collisionMetrics": collision_metrics,
        "mutationControls": mutation_controls,
        "cachedTerminalLedger": cached_ledger,
        "retracedTerminalLedger": retraced_ledger,
        "checks": checks,
        "artifacts": {
            "initialRawLinear": artifact(initial_raw_path),
            "cachedRawLinear": artifact(cached_raw_path),
            "retracedRawLinear": artifact(retraced_raw_path),
            "disabledCacheRawLinear": artifact(disabled_raw_path),
            "cachedCollisions": artifact(cached_collision_path),
            "retracedCollisions": artifact(retraced_collision_path),
            "cachedDisplay": artifact(cached_ppm_path),
            "retracedDisplay": artifact(retraced_ppm_path),
        },
        "rendererTail": renderer_tail,
        "failures": failures,
    }
    report_path = out_dir / "mri_transport_cache_validation.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    print(
        f"MRI_TRANSPORT_CACHE_{'PASS' if not failures else 'FAIL'} "
        f"report={report_path}"
    )
    raise SystemExit(0 if not failures else 1)


if __name__ == "__main__":
    main()
