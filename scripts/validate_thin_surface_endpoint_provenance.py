#!/usr/bin/env python3
"""Validate scoped thin-surface endpoint and Metal-product provenance.

This harness executes an already-built ``Blackhole`` binary directly.  It
does not build, select, or silently substitute a renderer product.  The
supplied executable and its adjacent ``default.metallib`` therefore form the
product pair under test.

The result is deliberately named ``PASS-SCOPED``.  These checks establish
deterministic endpoint/status bookkeeping and exact GPU-binary provenance for
two small renderer fixtures; they do not promote the complete scientific
renderer or validate its physical model against an external code.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


WIDTH = 8
HEIGHT = 6
COLLISION_STRIDE = 64
HIT_OFFSET = 0
TERMINAL_STATUS_OFFSET = 12
TRACE_KERNEL = "renderBHClassicGlobal"
STATUS_NAMES = {
    0: "unset",
    1: "disk-hit",
    2: "horizon-capture",
    3: "outer-escape",
    4: "invalid-state",
    5: "step-limit",
    6: "adaptive-reject-limit",
}
IMPLEMENTATION_IDS = {
    0: "legacy-thin-surface-v1",
    2: "precision-thin-profile-v1",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--binary",
        type=Path,
        help="already-built Blackhole executable; default.metallib must be adjacent",
    )
    source.add_argument(
        "--product-dir",
        type=Path,
        help="directory containing Blackhole and default.metallib",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/private/tmp/bh_thin_surface_endpoint_provenance"),
    )
    parser.add_argument("--timeout-seconds", type=float, default=180.0)
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def regular_nonempty(path: Path) -> bool:
    try:
        mode = path.stat().st_mode
        return stat.S_ISREG(mode) and path.stat().st_size > 0
    except OSError:
        return False


def prepare_output_dir(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    repository = Path(__file__).resolve().parents[1]
    protected = {
        Path("/").resolve(),
        Path.home().resolve(),
        repository,
    }
    if resolved in protected or repository in resolved.parents or len(resolved.parts) < 3:
        raise ValueError(f"refusing to replace unsafe output directory: {resolved}")
    if resolved.exists():
        if resolved.is_symlink() or not resolved.is_dir():
            raise ValueError(f"output path is not a replaceable directory: {resolved}")
        shutil.rmtree(resolved)
    resolved.mkdir(parents=True)
    return resolved


def add_check(
    checks: list[dict[str, Any]],
    name: str,
    passed: bool,
    *,
    expected: Any,
    observed: Any,
    details: Any | None = None,
) -> None:
    row: dict[str, Any] = {
        "name": name,
        "passed": bool(passed),
        "expected": expected,
        "observed": observed,
    }
    if details is not None:
        row["details"] = details
    checks.append(row)


def output_paths(case_dir: Path) -> dict[str, Path]:
    image = case_dir / "image.png"
    collision = case_dir / "image.collisions.bin"
    return {
        "image": image,
        "collision": collision,
        "collisionMetadata": Path(str(collision) + ".json"),
        "physicsMetadata": Path(str(image) + ".physics.json"),
        "exposureMetadata": Path(str(image) + ".exposure_debug.json"),
    }


def common_render_arguments(
    case_dir: Path,
    *,
    mode_id: int,
    metric: str = "schwarzschild",
    spin: float = 0.0,
    cam_z: float = 3.0,
    debug: bool = True,
) -> list[str]:
    if mode_id == 0:
        mode_arguments = ["--disk-mode", "thin"]
    elif mode_id == 2:
        # This compatibility spelling intentionally selects function constant
        # 2.  It must not be confused with --disk-mode thin (constant 0).
        mode_arguments = ["--disk-physics", "thin"]
    else:
        raise ValueError(f"unsupported fixture mode: {mode_id}")

    arguments = [
        "--width", str(WIDTH),
        "--height", str(HEIGHT),
        "--preset", "fast",
        "--metric", metric,
        "--spin", str(spin),
        "--camX", "10",
        "--camY", "0",
        "--camZ", str(cam_z),
        "--rcp", "100",
        *mode_arguments,
        "--presentation-mode", "scientific",
        "--look", "linear",
        "--background", "off",
        # Keep the persisted CollisionInfo path explicit.  Direct-linear
        # execution would not provide the endpoint/status records under test.
        "--trace-hdr-direct", "off",
        "--output", str(output_paths(case_dir)["image"]),
    ]
    if debug:
        arguments.append("--debug")
    return arguments


def execute(
    binary: Path,
    case_dir: Path,
    arguments: Iterable[str],
    *,
    timeout_seconds: float,
    metallib_override: str | None = None,
) -> dict[str, Any]:
    case_dir.mkdir(parents=True, exist_ok=True)
    command = [str(binary), *arguments]
    environment = dict(os.environ)
    # Baseline cases must prove executable-adjacent selection even if the
    # invoking shell happens to contain an override.
    environment.pop("BH_METALLIB_PATH", None)
    if metallib_override is not None:
        environment["BH_METALLIB_PATH"] = metallib_override

    try:
        completed = subprocess.run(
            command,
            cwd=case_dir,
            env=environment,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        returncode: int | None = completed.returncode
        stdout = completed.stdout
        stderr = completed.stderr
        timed_out = False
    except subprocess.TimeoutExpired as error:
        returncode = None
        stdout = error.stdout if isinstance(error.stdout, str) else ""
        stderr = error.stderr if isinstance(error.stderr, str) else ""
        stderr += f"\nvalidator timeout after {timeout_seconds:g} seconds\n"
        timed_out = True

    (case_dir / "stdout.log").write_text(stdout, encoding="utf-8")
    (case_dir / "stderr.log").write_text(stderr, encoding="utf-8")
    (case_dir / "command.json").write_text(
        json.dumps(
            {
                "argv": command,
                "cwd": str(case_dir),
                "BH_METALLIB_PATH": metallib_override,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "command": command,
        "cwd": str(case_dir),
        "returnCode": returncode,
        "timedOut": timed_out,
        "stdoutPath": str(case_dir / "stdout.log"),
        "stderrPath": str(case_dir / "stderr.log"),
        "stdoutTail": stdout[-2000:],
        "stderrTail": stderr[-2000:],
    }


def load_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def collision_summary(path: Path, stride: int) -> dict[str, Any] | None:
    try:
        payload = path.read_bytes()
    except OSError:
        return None
    if stride <= 0 or len(payload) % stride != 0:
        return {
            "byteSize": len(payload),
            "recordCount": None,
            "hitCount": None,
            "statusCounts": {},
            "unknownStatusCounts": {},
        }

    hits: list[int] = []
    statuses: list[int] = []
    for offset in range(0, len(payload), stride):
        if offset + max(HIT_OFFSET, TERMINAL_STATUS_OFFSET) + 4 > len(payload):
            break
        hits.append(struct.unpack_from("<I", payload, offset + HIT_OFFSET)[0])
        statuses.append(
            struct.unpack_from("<I", payload, offset + TERMINAL_STATUS_OFFSET)[0]
        )
    counts = Counter(statuses)
    return {
        "byteSize": len(payload),
        "recordCount": len(statuses),
        "hitCount": sum(value != 0 for value in hits),
        "hitFlagCounts": {str(key): value for key, value in sorted(Counter(hits).items())},
        "statusCounts": {
            STATUS_NAMES[status]: counts.get(status, 0)
            for status in sorted(STATUS_NAMES)
        },
        "statusIDCounts": {
            str(key): value for key, value in sorted(counts.items())
        },
        "unknownStatusCounts": {
            str(key): value
            for key, value in sorted(counts.items())
            if key not in STATUS_NAMES
        },
    }


def validate_metadata_contract(
    checks: list[dict[str, Any]],
    *,
    prefix: str,
    metadata: dict[str, Any] | None,
    mode_id: int,
    metallib: Path,
    metallib_digest: str,
    expected_policy: str,
    expect_collision_kernel: bool,
) -> None:
    add_check(
        checks,
        f"{prefix}.metadata-readable",
        metadata is not None,
        expected="valid JSON object",
        observed="valid JSON object" if metadata is not None else "missing or invalid",
    )
    if metadata is None:
        return

    observed_ids = {
        "diskPhysicsModeID": metadata.get("diskPhysicsModeID"),
        "metalFunctionConstantPhysicsMode": metadata.get(
            "metalFunctionConstantPhysicsMode"
        ),
    }
    add_check(
        checks,
        f"{prefix}.physics-mode-specialization",
        all(value == mode_id for value in observed_ids.values()),
        expected={key: mode_id for key in observed_ids},
        observed=observed_ids,
    )
    add_check(
        checks,
        f"{prefix}.implementation-label",
        metadata.get("diskPhysicsImplementationID") == IMPLEMENTATION_IDS[mode_id],
        expected=IMPLEMENTATION_IDS[mode_id],
        observed=metadata.get("diskPhysicsImplementationID"),
    )
    add_check(
        checks,
        f"{prefix}.metallib-sha256",
        metadata.get("metalLibrarySHA256") == metallib_digest,
        expected=metallib_digest,
        observed=metadata.get("metalLibrarySHA256"),
    )
    recorded_path = metadata.get("metalLibraryPath")
    try:
        path_matches = isinstance(recorded_path, str) and Path(recorded_path).resolve() == metallib.resolve()
    except OSError:
        path_matches = False
    add_check(
        checks,
        f"{prefix}.metallib-path",
        path_matches,
        expected=str(metallib.resolve()),
        observed=recorded_path,
    )
    add_check(
        checks,
        f"{prefix}.metallib-load-policy",
        metadata.get("metalLibraryLoadPolicy") == expected_policy,
        expected=expected_policy,
        observed=metadata.get("metalLibraryLoadPolicy"),
    )

    actual_kernel = metadata.get("metalTraceExecutionKernelName")
    if expect_collision_kernel:
        collision_kernel = metadata.get("metalCollisionTraceKernelName")
        kernel_passed = (
            actual_kernel == TRACE_KERNEL and collision_kernel == TRACE_KERNEL
        )
        add_check(
            checks,
            f"{prefix}.actual-trace-kernel",
            kernel_passed,
            expected={
                "metalTraceExecutionKernelName": TRACE_KERNEL,
                "metalCollisionTraceKernelName": TRACE_KERNEL,
            },
            observed={
                "metalTraceExecutionKernelName": actual_kernel,
                "metalCollisionTraceKernelName": collision_kernel,
            },
        )
    else:
        add_check(
            checks,
            f"{prefix}.actual-trace-kernel-recorded",
            isinstance(actual_kernel, str) and bool(actual_kernel),
            expected="non-empty actual execution kernel",
            observed=actual_kernel,
        )


def validate_debug_render(
    checks: list[dict[str, Any]],
    *,
    prefix: str,
    paths: dict[str, Path],
    mode_id: int,
    metallib: Path,
    metallib_digest: str,
    expected_policy: str,
) -> dict[str, Any]:
    metadata = load_json(paths["collisionMetadata"])
    validate_metadata_contract(
        checks,
        prefix=prefix,
        metadata=metadata,
        mode_id=mode_id,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy=expected_policy,
        expect_collision_kernel=True,
    )

    observed_stride = metadata.get("collisionStride") if metadata else None
    add_check(
        checks,
        f"{prefix}.collision-stride",
        observed_stride == COLLISION_STRIDE,
        expected=COLLISION_STRIDE,
        observed=observed_stride,
    )
    observed_dimensions = None
    if metadata is not None:
        observed_dimensions = {
            key: metadata.get(key)
            for key in ("width", "height", "outputWidth", "outputHeight")
        }
    expected_dimensions = {
        "width": WIDTH,
        "height": HEIGHT,
        "outputWidth": WIDTH,
        "outputHeight": HEIGHT,
    }
    add_check(
        checks,
        f"{prefix}.exact-fixture-dimensions",
        observed_dimensions == expected_dimensions,
        expected=expected_dimensions,
        observed=observed_dimensions,
    )
    summary = collision_summary(
        paths["collision"],
        observed_stride if isinstance(observed_stride, int) else COLLISION_STRIDE,
    )
    expected_size = WIDTH * HEIGHT * COLLISION_STRIDE
    add_check(
        checks,
        f"{prefix}.collision-size",
        summary is not None and summary.get("byteSize") == expected_size,
        expected=expected_size,
        observed=None if summary is None else summary.get("byteSize"),
    )
    add_check(
        checks,
        f"{prefix}.collision-record-count",
        summary is not None and summary.get("recordCount") == WIDTH * HEIGHT,
        expected=WIDTH * HEIGHT,
        observed=None if summary is None else summary.get("recordCount"),
    )
    add_check(
        checks,
        f"{prefix}.hit-count-positive",
        summary is not None and isinstance(summary.get("hitCount"), int)
        and summary["hitCount"] > 0,
        expected="> 0",
        observed=None if summary is None else summary.get("hitCount"),
    )
    unset = None if summary is None else summary["statusCounts"].get("unset")
    add_check(
        checks,
        f"{prefix}.terminal-unset-zero",
        unset == 0,
        expected=0,
        observed=unset,
        details={"terminalStatusByteOffset": TERMINAL_STATUS_OFFSET},
    )
    unknown = None if summary is None else summary.get("unknownStatusCounts")
    add_check(
        checks,
        f"{prefix}.terminal-status-domain",
        unknown == {},
        expected={},
        observed=unknown,
    )
    add_check(
        checks,
        f"{prefix}.png-exists",
        regular_nonempty(paths["image"]),
        expected="regular non-empty PNG",
        observed=(paths["image"].stat().st_size if paths["image"].exists() else None),
    )
    return {
        "metadataPath": str(paths["collisionMetadata"]),
        "collisionPath": str(paths["collision"]),
        "imagePath": str(paths["image"]),
        "collision": summary,
        "metadataProvenance": None
        if metadata is None
        else {
            key: metadata.get(key)
            for key in (
                "diskPhysicsModeID",
                "metalFunctionConstantPhysicsMode",
                "diskPhysicsImplementationID",
                "metalTraceExecutionKernelName",
                "metalCollisionTraceKernelName",
                "metalLibraryLoadPolicy",
                "metalLibraryPath",
                "metalLibrarySHA256",
                "collisionStride",
            )
        },
    }


def validate_byte_exact(
    checks: list[dict[str, Any]],
    *,
    prefix: str,
    left: dict[str, Path],
    right: dict[str, Path],
) -> dict[str, Any]:
    evidence: dict[str, Any] = {}
    for key in ("collision", "image"):
        left_path = left[key]
        right_path = right[key]
        left_sha = sha256(left_path) if regular_nonempty(left_path) else None
        right_sha = sha256(right_path) if regular_nonempty(right_path) else None
        evidence[key] = {"leftSHA256": left_sha, "rightSHA256": right_sha}
        add_check(
            checks,
            f"{prefix}.{key}-byte-exact",
            left_sha is not None and left_sha == right_sha,
            expected=left_sha or "baseline artifact",
            observed=right_sha,
        )
    return evidence


def validate_no_renderer_outputs(
    checks: list[dict[str, Any]], prefix: str, paths: dict[str, Path]
) -> None:
    observed = {
        key: str(path)
        for key, path in paths.items()
        if path.exists()
    }
    add_check(
        checks,
        f"{prefix}.no-render-output",
        not observed,
        expected={},
        observed=observed,
    )


def main() -> int:
    args = parse_args()
    binary_input = args.binary if args.binary is not None else args.product_dir / "Blackhole"
    binary = binary_input.expanduser().resolve()
    metallib = binary.parent / "default.metallib"

    try:
        out_dir = prepare_output_dir(args.out_dir)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2

    checks: list[dict[str, Any]] = []
    runs: dict[str, Any] = {}
    evidence: dict[str, Any] = {}

    add_check(
        checks,
        "product.binary-executable",
        regular_nonempty(binary) and os.access(binary, os.X_OK),
        expected="regular non-empty executable",
        observed=str(binary),
    )
    add_check(
        checks,
        "product.adjacent-metallib",
        regular_nonempty(metallib),
        expected="regular non-empty default.metallib adjacent to executable",
        observed=str(metallib),
    )
    if not (regular_nonempty(binary) and os.access(binary, os.X_OK) and regular_nonempty(metallib)):
        report = {
            "status": "FAIL-SCOPED",
            "scope": "thin-surface endpoint/status and Metal-product provenance",
            "scientificPromotionClaimed": False,
            "checks": checks,
        }
        report_path = out_dir / "thin_surface_endpoint_provenance.json"
        report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        print("FAIL-SCOPED")
        print(f"report: {report_path}")
        return 1


    binary_digest = sha256(binary)
    metallib_digest = sha256(metallib)

    def successful_run(name: str, mode_id: int, **options: Any) -> tuple[dict[str, Path], dict[str, Any]]:
        case_dir = out_dir / name
        paths = output_paths(case_dir)
        run = execute(
            binary,
            case_dir,
            common_render_arguments(case_dir, mode_id=mode_id, **options),
            timeout_seconds=args.timeout_seconds,
        )
        runs[name] = run
        add_check(
            checks,
            f"{name}.exit-code",
            run["returnCode"] == 0 and not run["timedOut"],
            expected=0,
            observed=run["returnCode"],
        )
        return paths, run

    fc0_paths, _ = successful_run("fc0_baseline", 0)
    evidence["fc0Baseline"] = validate_debug_render(
        checks,
        prefix="fc0_baseline",
        paths=fc0_paths,
        mode_id=0,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy="executable-adjacent-v1",
    )

    fc0_repeat_paths, _ = successful_run("fc0_repeat", 0)
    evidence["fc0Repeat"] = validate_debug_render(
        checks,
        prefix="fc0_repeat",
        paths=fc0_repeat_paths,
        mode_id=0,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy="executable-adjacent-v1",
    )
    evidence["fc0RepeatByteEquality"] = validate_byte_exact(
        checks,
        prefix="fc0_repeat",
        left=fc0_paths,
        right=fc0_repeat_paths,
    )

    fc2_paths, _ = successful_run("fc2_baseline", 2)
    evidence["fc2Baseline"] = validate_debug_render(
        checks,
        prefix="fc2_baseline",
        paths=fc2_paths,
        mode_id=2,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy="executable-adjacent-v1",
    )

    # The observer is placed strictly inside the emitting annulus.  This is a
    # singular initial-boundary configuration for a zero-thickness source and
    # must be rejected by the host before any render artifact is emitted.
    observer_cases = (
        ("fc0_observer_on_annulus_schwarzschild", "schwarzschild", 0.0),
        ("fc0_observer_on_annulus_kerr", "kerr", 0.9),
    )
    for name, metric, spin_value in observer_cases:
        case_dir = out_dir / name
        paths = output_paths(case_dir)
        run = execute(
            binary,
            case_dir,
            common_render_arguments(
                case_dir,
                mode_id=0,
                metric=metric,
                spin=spin_value,
                cam_z=0.0,
                debug=True,
            ),
            timeout_seconds=args.timeout_seconds,
        )
        runs[name] = run
        reason_present = "zero-thickness thin-surface observer lies on the emitting annulus" in run["stderrTail"]
        add_check(
            checks,
            f"{name}.fail-closed-exit",
            run["returnCode"] == 2 and reason_present and not run["timedOut"],
            expected={"returnCode": 2, "reason": "observer lies on emitting annulus"},
            observed={
                "returnCode": run["returnCode"],
                "reasonPresent": reason_present,
                "timedOut": run["timedOut"],
            },
        )
        validate_no_renderer_outputs(checks, name, paths)

    discard_dir = out_dir / "fc0_discard"
    discard_paths = output_paths(discard_dir)
    discard_run = execute(
        binary,
        discard_dir,
        common_render_arguments(discard_dir, mode_id=0, debug=False),
        timeout_seconds=args.timeout_seconds,
    )
    runs["fc0_discard"] = discard_run
    add_check(
        checks,
        "fc0_discard.exit-code",
        discard_run["returnCode"] == 0 and not discard_run["timedOut"],
        expected=0,
        observed=discard_run["returnCode"],
    )
    add_check(
        checks,
        "fc0_discard.physics-sidecar-exists",
        regular_nonempty(discard_paths["physicsMetadata"]),
        expected=str(discard_paths["physicsMetadata"]),
        observed=(
            discard_paths["physicsMetadata"].stat().st_size
            if discard_paths["physicsMetadata"].exists()
            else None
        ),
    )
    add_check(
        checks,
        "fc0_discard.collision-elided",
        not discard_paths["collision"].exists(),
        expected="no persisted CollisionInfo payload",
        observed=discard_paths["collision"].exists(),
    )
    validate_metadata_contract(
        checks,
        prefix="fc0_discard",
        metadata=load_json(discard_paths["physicsMetadata"]),
        mode_id=0,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy="executable-adjacent-v1",
        expect_collision_kernel=False,
    )

    override_dir = out_dir / "fc0_absolute_metallib_override"
    override_paths = output_paths(override_dir)
    override_run = execute(
        binary,
        override_dir,
        common_render_arguments(override_dir, mode_id=0, debug=True),
        timeout_seconds=args.timeout_seconds,
        metallib_override=str(metallib.resolve()),
    )
    runs["fc0_absolute_metallib_override"] = override_run
    add_check(
        checks,
        "fc0_absolute_metallib_override.exit-code",
        override_run["returnCode"] == 0 and not override_run["timedOut"],
        expected=0,
        observed=override_run["returnCode"],
    )
    evidence["fc0AbsoluteOverride"] = validate_debug_render(
        checks,
        prefix="fc0_absolute_metallib_override",
        paths=override_paths,
        mode_id=0,
        metallib=metallib,
        metallib_digest=metallib_digest,
        expected_policy="environment-explicit-v1",
    )
    evidence["fc0AbsoluteOverrideByteEquality"] = validate_byte_exact(
        checks,
        prefix="fc0_absolute_metallib_override",
        left=fc0_paths,
        right=override_paths,
    )

    relative_dir = out_dir / "fc0_relative_metallib_override"
    relative_paths = output_paths(relative_dir)
    relative_run = execute(
        binary,
        relative_dir,
        common_render_arguments(relative_dir, mode_id=0, debug=True),
        timeout_seconds=args.timeout_seconds,
        metallib_override="default.metallib",
    )
    runs["fc0_relative_metallib_override"] = relative_run
    relative_reason = "BH_METALLIB_PATH must be absolute" in relative_run["stderrTail"]
    add_check(
        checks,
        "fc0_relative_metallib_override.fail-closed-exit",
        relative_run["returnCode"] == 3
        and relative_reason
        and not relative_run["timedOut"],
        expected={"returnCode": 3, "reason": "BH_METALLIB_PATH must be absolute"},
        observed={
            "returnCode": relative_run["returnCode"],
            "reasonPresent": relative_reason,
            "timedOut": relative_run["timedOut"],
        },
    )
    validate_no_renderer_outputs(
        checks, "fc0_relative_metallib_override", relative_paths
    )

    final_binary_digest = sha256(binary) if regular_nonempty(binary) else None
    final_metallib_digest = sha256(metallib) if regular_nonempty(metallib) else None
    add_check(
        checks,
        "product.pair-unchanged-during-validation",
        final_binary_digest == binary_digest
        and final_metallib_digest == metallib_digest,
        expected={
            "binarySHA256": binary_digest,
            "metallibSHA256": metallib_digest,
        },
        observed={
            "binarySHA256": final_binary_digest,
            "metallibSHA256": final_metallib_digest,
        },
    )

    failed = [check for check in checks if not check["passed"]]
    status = "PASS-SCOPED" if not failed else "FAIL-SCOPED"
    report = {
        "status": status,
        "scope": "thin-surface endpoint/status and Metal-product provenance",
        "scientificPromotionClaimed": False,
        "scientificPromotionNote": (
            "This local deterministic/provenance fixture is necessary but not "
            "sufficient for scientific promotion; external trajectory, transfer, "
            "convergence, and source-model benchmarks remain separate gates."
        ),
        "buildPolicy": "no-build: supplied executable/product pair executed directly",
        "fixture": {
            "width": WIDTH,
            "height": HEIGHT,
            "collisionStride": COLLISION_STRIDE,
            "terminalStatusByteOffset": TERMINAL_STATUS_OFFSET,
            "binary": str(binary),
            "binarySHA256": binary_digest,
            "metallib": str(metallib.resolve()),
            "metallibSHA256": metallib_digest,
        },
        "summary": {
            "checkCount": len(checks),
            "passedCheckCount": len(checks) - len(failed),
            "failedCheckCount": len(failed),
            "failedChecks": [check["name"] for check in failed],
        },
        "checks": checks,
        "evidence": evidence,
        "runs": runs,
    }
    report_path = out_dir / "thin_surface_endpoint_provenance.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    print(status)
    print(
        f"checks: {len(checks) - len(failed)}/{len(checks)} passed; "
        f"failed={len(failed)}"
    )
    if failed:
        for check in failed:
            print(f"FAIL: {check['name']}: observed={check['observed']!r}")
    print(f"report: {report_path}")
    return 0 if status == "PASS-SCOPED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
