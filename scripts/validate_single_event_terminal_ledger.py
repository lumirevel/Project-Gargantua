#!/usr/bin/env python3
"""Validate fail-closed terminal accounting in the ordinary renderer.

This is a production-path validator, not an image-quality test.  It executes
the Release Swift/Metal product through full-frame collision64, direct HDR,
four-ray SSAA, five/seven-ray collision bundles, and tiled collision64 + HDR-file / TAA routes (the lite32 record was retired).
Every actually traced ray must be represented exactly once by disk hit,
horizon capture, or outer escape.  Unset, invalid, step-limit, adaptive-reject,
and hit/status consistency failures are fatal outside explicitly admitted
diagnostic outputs.

The negative gate builds a second metallib with the compile-only
BH_TERMINAL_LEDGER_TEST_INJECT_INVALID mutation.  The mutation changes one
direct primary/subray at pixel (0, 0) into InvalidState.  Passing this validator
therefore requires the real host renderer to reject the frame before compose;
parsing a synthetic buffer in Python is not accepted as evidence.
"""

from __future__ import annotations

from metal_trace_source import trace_source_files

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/bh_single_event_terminal_ledger")
DEFAULT_DERIVED = Path("/private/tmp/BlackholeDD_single_event_terminal_ledger")
DEFAULT_MUTATED_DERIVED = Path(
    "/private/tmp/BlackholeDD_single_event_terminal_ledger_mutated"
)
STATUS_NAMES = (
    "unset",
    "diskHit",
    "horizonCapture",
    "outerEscape",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)
FAILURE_NAMES = (
    "unset",
    "invalidState",
    "stepLimit",
    "adaptiveRejectLimit",
)
MUTATION = "BH_TERMINAL_LEDGER_TEST_INJECT_INVALID=1"


@dataclass(frozen=True)
class CommandResult:
    name: str
    command: list[str]
    log: Path
    returncode: int
    output: str

    def report(self) -> dict[str, Any]:
        return {
            "command": self.command,
            "log": str(self.log),
            "returncode": self.returncode,
        }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--derived-data", type=Path, default=DEFAULT_DERIVED)
    parser.add_argument(
        "--mutated-derived-data", type=Path, default=DEFAULT_MUTATED_DERIVED
    )
    parser.add_argument("--binary", type=Path, default=None)
    parser.add_argument("--mutated-binary", type=Path, default=None)
    parser.add_argument("--width", type=int, default=8)
    parser.add_argument("--height", type=int, default=6)
    parser.add_argument("--no-build", action="store_true")
    return parser.parse_args()


def run_command(
    name: str,
    command: list[str],
    run_dir: Path,
    *,
    require_success: bool | None,
    timeout: float = 600.0,
) -> CommandResult:
    print("+", " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
        timeout=timeout,
    )
    log = run_dir / f"{name}.log"
    log.write_text(completed.stdout, encoding="utf-8")
    result = CommandResult(
        name=name,
        command=command,
        log=log,
        returncode=completed.returncode,
        output=completed.stdout,
    )
    if require_success is True and completed.returncode != 0:
        raise RuntimeError(
            f"{name} failed with exit {completed.returncode}; see {log}\n"
            f"{completed.stdout[-2500:]}"
        )
    if require_success is False and completed.returncode == 0:
        raise RuntimeError(f"{name} unexpectedly succeeded; see {log}")
    return result


def build_product(
    name: str,
    derived_data: Path,
    run_dir: Path,
    *,
    mutated: bool,
) -> CommandResult:
    command = [
        "xcodebuild",
        "-project",
        "Blackhole.xcodeproj",
        "-scheme",
        "Blackhole",
        "-configuration",
        "Release",
        "-derivedDataPath",
        str(derived_data),
        "CODE_SIGNING_ALLOWED=NO",
    ]
    if mutated:
        command.append(f"MTL_PREPROCESSOR_DEFINITIONS=$(inherited) {MUTATION}")
    command.append("build")
    return run_command(
        name, command, run_dir, require_success=True, timeout=900.0
    )


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def render_base(
    binary: Path,
    output: Path,
    *,
    width: int,
    height: int,
    max_steps: int = 3200,
) -> list[str]:
    return [
        str(binary),
        "--width",
        str(width),
        "--height",
        str(height),
        "--preset",
        "fast",
        "--metric",
        "schwarzschild",
        "--spin",
        "0",
        "--camX",
        "10",
        "--camY",
        "0",
        "--camZ",
        "3",
        "--fov",
        "45",
        "--observer-frame",
        "static",
        "--disk-mode",
        "thin",
        "--disk-model",
        "flow",
        "--presentation-mode",
        "scientific",
        "--look",
        "linear",
        "--realism-profile",
        "physical",
        "--background",
        "off",
        "--maxSteps",
        str(max_steps),
        "--h",
        "0.02",
        "--output",
        str(output),
    ]


def parse_fail_closed(output: str) -> dict[str, Any]:
    match = re.search(
        r"single-event trace failed closed: expected=(\d+), "
        r"terminalTotal=(\d+), accepted=(\d+), raysPerPixel=(\d+), "
        r"failures=\[([^\]]+)\]",
        output,
    )
    if match is None:
        raise ValueError("renderer failure has no single-event terminal ledger")
    failures = {
        key: int(value)
        for key, value in re.findall(r'"([A-Za-z]+)":\s*(\d+)', match.group(5))
    }
    required = {
        "unset",
        "invalid",
        "stepLimit",
        "adaptiveReject",
        "consistencyFailures",
    }
    if set(failures) != required:
        raise ValueError(f"malformed fail-closed failure map: {failures}")
    return {
        "expected": int(match.group(1)),
        "terminalTotal": int(match.group(2)),
        "accepted": int(match.group(3)),
        "raysPerPixel": int(match.group(4)),
        "failures": failures,
    }


def ledger_summary(path: Path) -> dict[str, Any]:
    meta = load_json(path)
    counts = meta.get("rayTerminalCounts")
    if not isinstance(counts, dict) or set(counts) != set(STATUS_NAMES):
        raise ValueError(f"{path}: missing or malformed rayTerminalCounts")
    normalized = {name: int(counts[name]) for name in STATUS_NAMES}
    expected = int(meta.get("rayTerminalExpectedRays", -1))
    accepted = sum(normalized[name] for name in STATUS_NAMES[1:4])
    total = sum(normalized.values())
    return {
        "metadata": str(path),
        "metalLibrarySHA256": meta.get("metalLibrarySHA256"),
        "metalMathMode": meta.get("metalMathMode"),
        "collisionStride": int(meta.get("collisionStride", -1)),
        "kernel": meta.get("metalTraceExecutionKernelName"),
        "scope": meta.get("rayTerminalAccountingScope"),
        "expected": expected,
        "counts": normalized,
        "accepted": accepted,
        "total": total,
        "consistencyFailures": int(
            meta.get("rayTerminalConsistencyFailures", -1)
        ),
        "complete": meta.get("rayTerminalLedgerComplete"),
        "diagnosticExemption": meta.get("rayTerminalDiagnosticExemption"),
        "tileSize": int(meta.get("tileSize", -1)),
        "rayBundleSSAA": bool(meta.get("rayBundleSSAA", False)),
        "rayBundleJacobian": bool(meta.get("rayBundleJacobian", False)),
    }


def normal_ledger_ok(
    summary: dict[str, Any],
    *,
    expected: int,
    scope: str,
    normal_metallib_sha: str,
) -> bool:
    return (
        summary["expected"] == expected
        and summary["accepted"] == expected
        and summary["total"] == expected
        and all(summary["counts"][name] == 0 for name in FAILURE_NAMES)
        and summary["consistencyFailures"] == 0
        and summary["complete"] is True
        and summary["diagnosticExemption"] == "none"
        and summary["scope"] == scope
        and summary["metalMathMode"] == "safe-precise"
        and summary["metalLibrarySHA256"] == normal_metallib_sha
    )


def source_hashes() -> dict[str, str]:
    paths = (
        "Blackhole/Sources/Core/ABI/PackedParams.swift",
        "Blackhole/Sources/Render/Core/Resources.swift",
        "Blackhole/Sources/Render/Trace/RenderTraceTile.swift",
        "Blackhole/Sources/Render/Trace/RenderTraceCompletion.swift",
        "Blackhole/Sources/Render/Trace/RenderTraceRuntime.swift",
        "Blackhole/Sources/Render/Trace/RenderTracePhase.swift",
        "Blackhole/Sources/Render/Core/RenderExecution.swift",
        "Blackhole/Sources/Render/Core/RenderOutputs.swift",
        "Blackhole/Metal/Compose/kernels.metalh",
        *(str(path.relative_to(ROOT)) for path in
          trace_source_files(ROOT / "Blackhole/Metal/volume_rt.metal")),
    )
    return {relative: sha256(ROOT / relative) for relative in paths}


def main() -> None:
    args = parse_args()
    if args.width < 4 or args.height < 4:
        raise SystemExit("fixtures require at least 4x4 pixels")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime())
    run_dir = args.out_dir / "runs" / f"{stamp}Z-{os.getpid()}"
    run_dir.mkdir(parents=True, exist_ok=False)

    commands: dict[str, dict[str, Any]] = {}
    if not args.no_build and args.binary is None:
        commands["normalBuild"] = build_product(
            "normal_build", args.derived_data, run_dir, mutated=False
        ).report()
    if not args.no_build and args.mutated_binary is None:
        commands["mutatedBuild"] = build_product(
            "mutated_build", args.mutated_derived_data, run_dir, mutated=True
        ).report()

    binary = (
        args.binary
        if args.binary is not None
        else args.derived_data / "Build/Products/Release/Blackhole"
    ).resolve()
    mutated_binary = (
        args.mutated_binary
        if args.mutated_binary is not None
        else args.mutated_derived_data / "Build/Products/Release/Blackhole"
    ).resolve()
    for label, product in (("normal", binary), ("mutated", mutated_binary)):
        if not product.is_file() or not os.access(product, os.X_OK):
            raise FileNotFoundError(f"{label} Release renderer missing: {product}")

    normal_metallib = binary.parent / "default.metallib"
    mutated_metallib = mutated_binary.parent / "default.metallib"
    for label, product in (
        ("normal", normal_metallib),
        ("mutated", mutated_metallib),
    ):
        if not product.is_file():
            raise FileNotFoundError(f"{label} metallib missing: {product}")

    for label, product in (("normal", binary), ("mutated", mutated_binary)):
        commands[f"{label}ABI"] = run_command(
            f"{label}_abi",
            [str(product), "--validate-packed-abi"],
            run_dir,
            require_success=True,
        ).report()

    normal_metallib_sha = sha256(normal_metallib)
    mutated_metallib_sha = sha256(mutated_metallib)
    width = args.width
    height = args.height
    pixels = width * height
    cases: dict[str, Any] = {}
    gates: dict[str, bool] = {}

    def success_case(
        name: str,
        command: list[str],
        metadata: Path,
        *,
        expected: int,
        scope: str,
        output: Path,
        collision_stride: int,
        kernel: str,
    ) -> tuple[CommandResult, dict[str, Any]]:
        result = run_command(
            name, command, run_dir, require_success=True, timeout=300.0
        )
        summary = ledger_summary(metadata)
        cases[name] = {**result.report(), "ledger": summary}
        gates[f"{name}_output_exists"] = output.is_file()
        gates[f"{name}_ledger_exact_and_complete"] = normal_ledger_ok(
            summary,
            expected=expected,
            scope=scope,
            normal_metallib_sha=normal_metallib_sha,
        )
        gates[f"{name}_storage_and_kernel"] = (
            summary["collisionStride"] == collision_stride
            and summary["kernel"] == kernel
        )
        return result, summary

    collision_image = run_dir / "collision64_full_gpu.ppm"
    collision_file = run_dir / "collision64_full_gpu.collisions.bin"
    collision_command = render_base(
        binary, collision_image, width=width, height=height
    ) + [
        "--teff-model",
        "nt",
        "--trace-hdr-direct",
        "off",
        "--debug",
        "--collisions-out",
        str(collision_file),
    ]
    collision_result, _ = success_case(
        "collision64_full_gpu",
        collision_command,
        Path(str(collision_file) + ".json"),
        expected=pixels,
        scope="collision64-host-scan-one-primary-ray-per-pixel-v1",
        output=collision_image,
        collision_stride=64,
        kernel="renderBHClassicGlobal",
    )
    gates["collision64_full_gpu_compose_executed"] = (
        "compose path=gpu-full-compose" in collision_result.output
        and "trace path=collision64 full-frame" in collision_result.output
    )

    direct_image = run_dir / "direct_one_ray.ppm"
    direct_command = render_base(
        binary, direct_image, width=width, height=height
    ) + ["--teff-model", "nt", "--trace-hdr-direct", "on"]
    direct_result, direct_summary = success_case(
        "direct_one_ray",
        direct_command,
        Path(str(direct_image) + ".physics.json"),
        expected=pixels,
        scope="direct-linear-one-primary-ray-per-pixel-v1",
        output=direct_image,
        collision_stride=64,
        kernel="renderBHLinearGlobal",
    )
    gates["direct_one_ray_full_gpu_path"] = (
        "trace path=hdr32 direct full-frame" in direct_result.output
        and "compose path=gpu-full-compose" in direct_result.output
    )

    direct_ssaa_image = run_dir / "direct_ssaa4.ppm"
    direct_ssaa_command = render_base(
        binary, direct_ssaa_image, width=width, height=height
    ) + [
        "--teff-model",
        "grmhd-hybrid",
        "--ray-bundle",
        "on",
        "--trace-hdr-direct",
        "on",
    ]
    _, direct_ssaa_summary = success_case(
        "direct_ssaa4",
        direct_ssaa_command,
        Path(str(direct_ssaa_image) + ".physics.json"),
        expected=pixels * 4,
        scope="direct-linear-four-radiance-subrays-per-pixel-v1",
        output=direct_ssaa_image,
        collision_stride=64,
        kernel="renderBHLinearGlobal",
    )
    gates["direct_ssaa4_mode_recorded"] = (
        direct_ssaa_summary["rayBundleSSAA"]
        and not direct_ssaa_summary["rayBundleJacobian"]
    )

    bundle5_image = run_dir / "collision_bundle5.ppm"
    bundle5_command = render_base(
        binary, bundle5_image, width=width, height=height
    ) + [
        "--teff-model",
        "grmhd-hybrid",
        "--ray-bundle",
        "on",
        "--trace-hdr-direct",
        "off",
    ]
    _, bundle5_summary = success_case(
        "collision_bundle5",
        bundle5_command,
        Path(str(bundle5_image) + ".physics.json"),
        expected=pixels * 5,
        scope="collision-bundle-center-plus-four-radiance-rays-v1",
        output=bundle5_image,
        collision_stride=64,
        kernel="renderBHBundleGlobal",
    )
    gates["collision_bundle5_mode_recorded"] = (
        bundle5_summary["rayBundleSSAA"]
        and not bundle5_summary["rayBundleJacobian"]
    )

    bundle7_image = run_dir / "collision_bundle7_tiled.ppm"
    bundle7_command = render_base(
        binary, bundle7_image, width=width, height=height
    ) + [
        "--teff-model",
        "grmhd-hybrid",
        "--ray-bundle",
        "jacobian",
        "--trace-hdr-direct",
        "off",
        "--tile-size",
        "4",
    ]
    bundle7_result, bundle7_summary = success_case(
        "collision_bundle7_tiled",
        bundle7_command,
        Path(str(bundle7_image) + ".physics.json"),
        expected=pixels * 7,
        scope=(
            "collision-bundle-center-plus-four-radiance-plus-two-"
            "differential-rays-v1"
        ),
        output=bundle7_image,
        collision_stride=64,
        kernel="renderBHBundleGlobal",
    )
    gates["collision_bundle7_mode_and_tiling_recorded"] = (
        bundle7_summary["rayBundleSSAA"]
        and bundle7_summary["rayBundleJacobian"]
        and bundle7_summary["tileSize"] == 4
        and "tile rendering enabled: 4x4" in bundle7_result.output
    )

    taa_image = run_dir / "c64_tiled_taa3.ppm"
    taa_linear = run_dir / "c64_tiled_taa3.linear32f32"
    taa_command = render_base(
        binary, taa_image, width=width, height=height
    ) + [
        "--teff-model",
        "nt",
        "--trace-hdr-direct",
        "off",
        "--linear32-intermediate",
        "--linear32-out",
        str(taa_linear),
        "--tile-size",
        "4",
        "--taa-samples",
        "3",
    ]
    taa_result, taa_summary = success_case(
        "c64_tiled_taa3",
        taa_command,
        Path(str(taa_linear) + ".json"),
        expected=pixels,
        scope="collision64-host-scan-one-primary-ray-per-pixel-v1",
        output=taa_image,
        collision_stride=64,
        kernel="renderBHClassic",
    )
    gates["c64_tiled_taa3_all_passes_executed"] = (
        taa_result.output.count("taa pass ") == 3
        and "taa: averaged 3 jittered passes" in taa_result.output
        and "trace path=collision64 tile trace + hdr32 file intermediate"
        in taa_result.output
        and "tile rendering enabled: 4x4" in taa_result.output
        and taa_linear.is_file()
        and taa_summary["tileSize"] == 4
    )

    failed_image = run_dir / "must_not_exist_step_limit.ppm"
    failed_command = render_base(
        binary,
        failed_image,
        width=width,
        height=height,
        max_steps=1,
    ) + ["--teff-model", "nt", "--trace-hdr-direct", "off"]
    failed_result = run_command(
        "natural_step_limit_failure",
        failed_command,
        run_dir,
        require_success=False,
        timeout=300.0,
    )
    failed_ledger = parse_fail_closed(failed_result.output)
    cases["natural_step_limit_failure"] = {
        **failed_result.report(),
        "failureLedger": failed_ledger,
    }
    gates["natural_step_limit_fails_before_output"] = (
        failed_result.returncode != 0
        and "Code=127" in failed_result.output
        and not failed_image.exists()
        and not Path(str(failed_image) + ".physics.json").exists()
    )
    gates["natural_step_limit_ledger_exact"] = (
        failed_ledger["expected"] == pixels
        and failed_ledger["terminalTotal"] == pixels
        and failed_ledger["accepted"] == 0
        and failed_ledger["raysPerPixel"] == 1
        and failed_ledger["failures"]
        == {
            "unset": 0,
            "invalid": 0,
            "stepLimit": pixels,
            "adaptiveReject": 0,
            "consistencyFailures": 0,
        }
    )

    debug_image = run_dir / "ray_terminal_debug.ppm"
    debug_linear = run_dir / "ray_terminal_debug.linear32f32"
    debug_command = render_base(
        binary,
        debug_image,
        width=width,
        height=height,
        max_steps=1,
    ) + [
        "--teff-model",
        "nt",
        "--trace-hdr-direct",
        "off",
        "--realism-debug",
        "ray-terminal",
        "--linear32-intermediate",
        "--linear32-out",
        str(debug_linear),
    ]
    debug_result = run_command(
        "ray_terminal_debug_exemption",
        debug_command,
        run_dir,
        require_success=True,
        timeout=300.0,
    )
    debug_summary = ledger_summary(Path(str(debug_linear) + ".json"))
    cases["ray_terminal_debug_exemption"] = {
        **debug_result.report(),
        "ledger": debug_summary,
    }
    gates["debug_exemption_is_explicit_and_incomplete"] = (
        debug_summary["expected"] == pixels
        and debug_summary["total"] == pixels
        and debug_summary["accepted"] == 0
        and debug_summary["counts"]["stepLimit"] == pixels
        and debug_summary["complete"] is False
        and debug_summary["diagnosticExemption"] == "ray-terminal-debug-only"
        and debug_summary["scope"]
        == "collision64-host-scan-one-primary-ray-per-pixel-v1"
        and "warning: terminal-ledger diagnostic exemption=ray-terminal-debug-only"
        in debug_result.output
        and debug_image.is_file()
    )

    mutated_image = run_dir / "must_not_exist_mutated_invalid.ppm"
    mutated_command = render_base(
        mutated_binary, mutated_image, width=width, height=height
    ) + ["--teff-model", "nt", "--trace-hdr-direct", "on"]
    mutated_result = run_command(
        "mutated_invalid_failure",
        mutated_command,
        run_dir,
        require_success=False,
        timeout=300.0,
    )
    mutated_ledger = parse_fail_closed(mutated_result.output)
    cases["mutated_invalid_failure"] = {
        **mutated_result.report(),
        "failureLedger": mutated_ledger,
    }
    gates["mutation_product_is_distinct"] = (
        normal_metallib_sha != mutated_metallib_sha
    )
    gates["mutated_invalid_fails_before_output"] = (
        mutated_result.returncode != 0
        and "Code=127" in mutated_result.output
        and not mutated_image.exists()
        and not Path(str(mutated_image) + ".physics.json").exists()
    )
    gates["mutated_invalid_ledger_exact"] = (
        mutated_ledger["expected"] == pixels
        and mutated_ledger["terminalTotal"] == pixels
        and mutated_ledger["accepted"] == pixels - 1
        and mutated_ledger["raysPerPixel"] == 1
        and mutated_ledger["failures"]
        == {
            "unset": 0,
            "invalid": 1,
            "stepLimit": 0,
            "adaptiveReject": 0,
            "consistencyFailures": 0,
        }
        and direct_summary["expected"] == mutated_ledger["expected"]
    )

    report = {
        "schema": "single_event_terminal_ledger_validation_v1",
        "status": "PASS-SCOPED" if all(gates.values()) else "FAIL",
        "passed": all(gates.values()),
        "scope": (
            "ordinary single-event renderer terminal accounting across the "
            "explicitly executed production paths"
        ),
        "products": {
            "normalBinary": str(binary),
            "normalBinarySHA256": sha256(binary),
            "normalMetallib": str(normal_metallib),
            "normalMetallibSHA256": normal_metallib_sha,
            "mutatedBinary": str(mutated_binary),
            "mutatedBinarySHA256": sha256(mutated_binary),
            "mutatedMetallib": str(mutated_metallib),
            "mutatedMetallibSHA256": mutated_metallib_sha,
            "mutationBuildSetting": MUTATION,
        },
        "sourceSHA256": source_hashes(),
        "gates": gates,
        "commands": commands,
        "cases": cases,
        "limitations": [
            (
                "The TAA sidecar intentionally records the first pass as the "
                "representative ledger. All three passes execute the same "
                "independent fail-closed check; any failing pass aborts before "
                "the averaged HDR/image output is produced."
            ),
            (
                "Observer-worldline shutter rays have a separate production "
                "validator. This suite targets the ordinary single-event path."
            ),
            (
                "The legacy internal variational-Jacobian shortcut is an "
                "estimator that does not call trace_single_ray or return a "
                "terminal event. It is outside this per-traced-ray ledger and "
                "must not be claimed as independently terminal-validated."
            ),
            (
                "A complete terminal ledger proves bookkeeping and fail-closed "
                "routing, not geodesic accuracy or radiative-transfer validity; "
                "those require the independent external benchmarks."
            ),
        ],
    }
    report_path = args.out_dir / "single_event_terminal_ledger_metrics.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    summary = {
        "status": report["status"],
        "report": str(report_path),
        "runDirectory": str(run_dir),
        "normalMetallibSHA256": normal_metallib_sha,
        "mutatedMetallibSHA256": mutated_metallib_sha,
        "failedGates": [name for name, passed in gates.items() if not passed],
        "expectedRaysByCase": {
            name: row["ledger"]["expected"]
            for name, row in cases.items()
            if "ledger" in row
        },
    }
    print(json.dumps(summary, indent=2, sort_keys=True))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
