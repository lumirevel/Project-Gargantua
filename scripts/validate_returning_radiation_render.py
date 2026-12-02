#!/usr/bin/env python3
"""Render repeated off/on pairs and validate the returning-radiation RAW signal."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import struct
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_returning_radiation_render")
WIDTH, HEIGHT = 96, 60
SCOPE = "fixed source/camera, scientific-linear float4 radiance/depth sidecar"


def binary_path() -> Path:
    derived = Path(os.environ.get("BH_DERIVED_DATA_PATH", "/private/tmp/BlackholeP0DD"))
    return derived / "Build/Products/Release/Blackhole"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_report(report: dict[str, object]) -> Path:
    report_path = OUT / "render_validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    return report_path


class ChildRenderFailure(RuntimeError):
    def __init__(self, child: dict[str, object]) -> None:
        super().__init__(f"renderer exited with status {child['returnCode']}")
        self.child = child


def render(enabled: bool, repeat_index: int) -> dict[str, object]:
    tag = "on" if enabled else "off"
    suffix = "" if repeat_index == 1 else f"_repeat{repeat_index:02d}"
    linear = OUT / f"returning_{tag}{suffix}.linear32f32"
    png = OUT / f"returning_{tag}{suffix}.png"
    stdout_path = OUT / f"returning_{tag}_repeat{repeat_index:02d}.stdout.txt"
    stderr_path = OUT / f"returning_{tag}_repeat{repeat_index:02d}.stderr.txt"
    for stale in (linear, Path(f"{linear}.json"), png, Path(f"{png}.exposure_debug.json")):
        stale.unlink(missing_ok=True)
    command = [
        str(binary_path()),
        "--disk-mode", "thin", "--disk-physics", "precision",
        "--metric", "kerr", "--spin", "0.9",
        "--camX", "0", "--camY", "-14", "--camZ", "2.5", "--fov", "55",
        "--width", str(WIDTH), "--height", str(HEIGHT),
        "--presentation-mode", "scientific", "--look", "linear", "--background", "off",
        "--disk-returning-rad", "1" if enabled else "0",
        "--linear32-intermediate", "--linear32-out", str(linear),
        "--output", str(png),
    ]
    try:
        child_environment = os.environ.copy()
        child_environment["BH_TRACE_PIPELINES"] = "1"
        completed = subprocess.run(
            command,
            cwd=ROOT,
            env=child_environment,
            check=False,
            text=True,
            capture_output=True,
        )
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
        return_code: int | None = completed.returncode
    except OSError as error:
        stdout = ""
        stderr = f"{type(error).__name__}: {error}\n"
        return_code = None
    stdout_path.write_text(stdout, encoding="utf-8")
    stderr_path.write_text(stderr, encoding="utf-8")
    child = {
        "repeat": repeat_index,
        "mode": tag,
        "command": command,
        "returnCode": return_code,
        "stdoutPath": str(stdout_path),
        "stdoutSHA256": sha256_file(stdout_path),
        "stderrPath": str(stderr_path),
        "stderrSHA256": sha256_file(stderr_path),
    }
    if return_code != 0:
        raise ChildRenderFailure(child)
    return {
        "linearPath": linear,
        "pngPath": png,
        "log": stdout + stderr,
        "child": child,
    }


def read_linear32(path: Path) -> list[tuple[float, float, float, float]]:
    payload = path.read_bytes()
    expected = WIDTH * HEIGHT * 16
    if len(payload) != expected:
        raise RuntimeError(f"unexpected linear32 byte count: {len(payload)} != {expected}")
    return list(struct.iter_unpack("<4f", payload))


def read_metadata(linear_path: Path) -> tuple[Path, dict[str, object]]:
    metadata_path = Path(f"{linear_path}.json")
    if not metadata_path.is_file():
        raise RuntimeError(f"missing linear32 metadata sidecar: {metadata_path}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(metadata, dict):
        raise RuntimeError(f"linear32 metadata is not a JSON object: {metadata_path}")
    return metadata_path, metadata


def metadata_contract(
    metadata: dict[str, object], *, returning_enabled: bool
) -> dict[str, object]:
    expected = {
        "presentationMode": "scientific",
        "look": "linear",
        "cameraModel": "legacy",
        "cameraProfile": "ideal",
        "cameraPsfSigmaPx": 0,
        "cameraReadNoise": 0,
        "cameraShotNoise": 0,
        "cameraFlareStrength": 0,
        "backgroundMode": "off",
        "diskPhysicsModeID": 2,
        "metalFunctionConstantPhysicsMode": 2,
        "diskReturningRad": 1 if returning_enabled else 0,
    }
    actual = {key: metadata.get(key) for key in expected}
    field_matches = {key: actual[key] == value for key, value in expected.items()}
    actual_trace_kernel = metadata.get("metalTraceExecutionKernelName")
    registered_trace_kernels = {
        metadata.get("metalCollisionTraceKernelName"),
        metadata.get("metalLiteTraceKernelName"),
        metadata.get("metalLinearTraceKernelName"),
    }
    execution_kernel_recorded = (
        isinstance(actual_trace_kernel, str)
        and bool(actual_trace_kernel)
        and actual_trace_kernel in registered_trace_kernels
    )
    library_sha256 = metadata.get("metalLibrarySHA256")
    library_hash_recorded = (
        isinstance(library_sha256, str)
        and len(library_sha256) == 64
        and all(character in "0123456789abcdef" for character in library_sha256)
    )
    passed = all(field_matches.values()) and execution_kernel_recorded and library_hash_recorded
    return {
        "passed": passed,
        "expected": expected,
        "actual": actual,
        "fieldMatches": field_matches,
        "actualTraceKernel": actual_trace_kernel,
        "registeredTraceKernels": sorted(
            value for value in registered_trace_kernels if isinstance(value, str)
        ),
        "executionKernelRecorded": execution_kernel_recorded,
        "metalLibrarySHA256": library_sha256,
        "metalLibraryHashRecorded": library_hash_recorded,
    }


def validate_pair(
    repeat_index: int,
    off_result: dict[str, object],
    on_result: dict[str, object],
) -> dict[str, object]:
    off_path = off_result["linearPath"]
    on_path = on_result["linearPath"]
    assert isinstance(off_path, Path) and isinstance(on_path, Path)
    off_log = off_result["log"]
    on_log = on_result["log"]
    assert isinstance(off_log, str) and isinstance(on_log, str)
    off_metadata_path, off_metadata = read_metadata(off_path)
    on_metadata_path, on_metadata = read_metadata(on_path)
    off_metadata_contract = metadata_contract(off_metadata, returning_enabled=False)
    on_metadata_contract = metadata_contract(on_metadata, returning_enabled=True)
    same_metal_library = (
        off_metadata_contract["metalLibrarySHA256"]
        == on_metadata_contract["metalLibrarySHA256"]
    )
    metadata_contract_passed = (
        bool(off_metadata_contract["passed"])
        and bool(on_metadata_contract["passed"])
        and same_metal_library
    )
    scientific_linear_pipeline_passed = (
        "pipeline-policy scientificLinear=true" in off_log
        and "pipeline-policy scientificLinear=true" in on_log
    )
    off = read_linear32(off_path)
    on = read_linear32(on_path)
    weights = (0.2126, 0.7152, 0.0722)
    sum_off = sum_on = 0.0
    ratios: list[float] = []
    depth_identical = True
    finite = True
    for a, b in zip(off, on):
        finite = finite and all(math.isfinite(value) for value in (*a, *b))
        depth_identical = depth_identical and struct.pack("<f", a[3]) == struct.pack("<f", b[3])
        la = sum(a[i] * weights[i] for i in range(3))
        lb = sum(b[i] * weights[i] for i in range(3))
        if la > 0.0:
            sum_off += la
            sum_on += lb
            ratios.append(lb / la)
    ratios.sort()
    integrated_ratio = sum_on / max(sum_off, 1.0e-30)
    median_ratio = ratios[len(ratios) // 2] if ratios else 0.0
    p95_ratio = ratios[min(int(0.95 * len(ratios)), len(ratios) - 1)] if ratios else 0.0
    physics_metric_passed = (
        finite
        and depth_identical
        and 1.0 < integrated_ratio < 1.25
        and 1.0 <= median_ratio < 1.25
        and "incident-power=" in on_log
        and "returning-radiation E(r) LUT:" in on_log
        and "returning-radiation E(r) LUT:" not in off_log
    )
    passed = (
        metadata_contract_passed
        and scientific_linear_pipeline_passed
        and physics_metric_passed
    )
    off_png = off_result["pngPath"]
    on_png = on_result["pngPath"]
    assert isinstance(off_png, Path) and isinstance(on_png, Path)
    return {
        "repeat": repeat_index,
        "passed": passed,
        "physicsMetricPassed": physics_metric_passed,
        "metadataContractPassed": metadata_contract_passed,
        "scientificLinearPipelinePassed": scientific_linear_pipeline_passed,
        "sameMetalLibrary": same_metal_library,
        "metadataContracts": {
            "off": off_metadata_contract,
            "on": on_metadata_contract,
        },
        "finite": finite,
        "depthIdentical": depth_identical,
        "radiantPixelCount": len(ratios),
        "integratedLuminanceRatioOnOverOff": integrated_ratio,
        "medianPixelLuminanceRatioOnOverOff": median_ratio,
        "p95PixelLuminanceRatioOnOverOff": p95_ratio,
        "outputs": {
            "off": {
                "linear32Path": str(off_path),
                "linear32SHA256": sha256_file(off_path),
                "metadataPath": str(off_metadata_path),
                "metadataSHA256": sha256_file(off_metadata_path),
                "pngPath": str(off_png),
                "pngSHA256": sha256_file(off_png),
            },
            "on": {
                "linear32Path": str(on_path),
                "linear32SHA256": sha256_file(on_path),
                "metadataPath": str(on_metadata_path),
                "metadataSHA256": sha256_file(on_metadata_path),
                "pngPath": str(on_png),
                "pngSHA256": sha256_file(on_png),
            },
        },
        "children": [off_result["child"], on_result["child"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--repeat", type=int, default=2,
        help="Number of fresh-process off/on pairs; every pair and hash must pass (default: 2)",
    )
    args = parser.parse_args()
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")

    OUT.mkdir(parents=True, exist_ok=True)
    renderer = binary_path()
    if not renderer.exists():
        write_report({
            "executed": False,
            "passed": False,
            "requestedRepeats": args.repeat,
            "failure": {
                "type": "missing-renderer",
                "path": str(renderer),
                "message": "build first or set BH_DERIVED_DATA_PATH",
            },
            "scope": SCOPE,
        })
        raise SystemExit(1)

    repeats: list[dict[str, object]] = []
    attempted_children: list[dict[str, object]] = []
    try:
        for repeat_index in range(1, args.repeat + 1):
            off_result = render(False, repeat_index)
            attempted_children.append(off_result["child"])
            on_result = render(True, repeat_index)
            attempted_children.append(on_result["child"])
            repeats.append(validate_pair(repeat_index, off_result, on_result))
    except ChildRenderFailure as error:
        write_report({
            "executed": True,
            "passed": False,
            "requestedRepeats": args.repeat,
            "completedRepeats": len(repeats),
            "rendererBinaryPath": str(renderer),
            "rendererBinarySHA256": sha256_file(renderer),
            "failure": {"type": "child-render", **error.child},
            "attemptedChildren": [*attempted_children, error.child],
            "repeats": repeats,
            "scope": SCOPE,
        })
        raise SystemExit(1)
    except (OSError, RuntimeError, AssertionError) as error:
        write_report({
            "executed": True,
            "passed": False,
            "requestedRepeats": args.repeat,
            "completedRepeats": len(repeats),
            "rendererBinaryPath": str(renderer),
            "rendererBinarySHA256": sha256_file(renderer),
            "attemptedChildren": attempted_children,
            "failure": {
                "type": "validation",
                "errorType": type(error).__name__,
                "message": str(error),
            },
            "repeats": repeats,
            "scope": SCOPE,
        })
        raise SystemExit(1)

    linear_hashes = {
        mode: [str(row["outputs"][mode]["linear32SHA256"]) for row in repeats]
        for mode in ("off", "on")
    }
    png_hashes = {
        mode: [str(row["outputs"][mode]["pngSHA256"]) for row in repeats]
        for mode in ("off", "on")
    }
    linear_deterministic = all(len(set(values)) == 1 for values in linear_hashes.values())
    png_deterministic = all(len(set(values)) == 1 for values in png_hashes.values())
    every_pair_passed = all(bool(row["passed"]) for row in repeats)
    every_pair_physics_metric_passed = all(
        bool(row["physicsMetricPassed"]) for row in repeats
    )
    every_pair_metadata_contract_passed = all(
        bool(row["metadataContractPassed"]) for row in repeats
    )
    every_pair_scientific_linear_pipeline_passed = all(
        bool(row["scientificLinearPipelinePassed"]) for row in repeats
    )
    passed = every_pair_passed and linear_deterministic and png_deterministic
    first = repeats[0]
    report = {
        "executed": True,
        "passed": passed,
        "repeatCount": len(repeats),
        "freshProcessRepeatGatePassed": passed,
        "freshProcessDefinition": (
            "Each off/on invocation is a new renderer process; no in-process Metal state is reused."
        ),
        "everyPairPhysicsMetricPassed": every_pair_physics_metric_passed,
        "everyPairMetadataContractPassed": every_pair_metadata_contract_passed,
        "everyPairScientificLinearPipelinePassed": (
            every_pair_scientific_linear_pipeline_passed
        ),
        "sameModeLinear32Deterministic": linear_deterministic,
        "sameModePNGDeterministic": png_deterministic,
        "sameModeLinear32SHA256": linear_hashes,
        "sameModePNGSHA256": png_hashes,
        "rendererBinaryPath": str(renderer),
        "rendererBinarySHA256": sha256_file(renderer),
        # Preserve the original single-pair summary keys for existing consumers.
        "finite": all(bool(row["finite"]) for row in repeats),
        "depthIdentical": all(bool(row["depthIdentical"]) for row in repeats),
        "radiantPixelCount": first["radiantPixelCount"],
        "integratedLuminanceRatioOnOverOff": first["integratedLuminanceRatioOnOverOff"],
        "medianPixelLuminanceRatioOnOverOff": first["medianPixelLuminanceRatioOnOverOff"],
        "p95PixelLuminanceRatioOnOverOff": first["p95PixelLuminanceRatioOnOverOff"],
        "repeats": repeats,
        "scope": SCOPE,
    }
    write_report(report)
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
