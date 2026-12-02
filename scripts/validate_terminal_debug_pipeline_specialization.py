#!/usr/bin/env python3
"""Regression test for the fail-closed terminal diagnostic compose path.

The terminal-status maps are already linear RGB when they leave the trace
kernel.  Scientific/linear presentation must therefore use the small
scientific compose specialization, finish within a bounded cold-start window,
and agree byte-for-byte between full-GPU and file-intermediate composition.
This test is a pipeline/evidence test; its deliberately incomplete rays are
not promotable scientific results.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_case(name: str, command: list[str], out_dir: Path, timeout: float) -> dict[str, Any]:
    env = os.environ.copy()
    env["BH_TRACE_PIPELINES"] = "1"
    started = time.monotonic()
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") + (exc.stderr or "")
        result = subprocess.CompletedProcess(command, 124, output)
        timed_out = True
    elapsed = time.monotonic() - started
    log_path = out_dir / f"{name}.log"
    log_path.write_text(result.stdout or "", encoding="utf-8")
    return {
        "command": command,
        "exitCode": result.returncode,
        "elapsedSeconds": elapsed,
        "timedOut": timed_out,
        "log": str(log_path),
        "output": result.stdout or "",
    }


def load_terminal_meta(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "expected": data.get("rayTerminalExpectedRays"),
        "counts": data.get("rayTerminalCounts"),
        "complete": data.get("rayTerminalLedgerComplete"),
        "exemption": data.get("rayTerminalDiagnosticExemption"),
        "scope": data.get("rayTerminalAccountingScope"),
        "consistencyFailures": data.get("rayTerminalConsistencyFailures"),
        "metalLibrarySHA256": data.get("metalLibrarySHA256"),
        "kernel": data.get("metalTraceExecutionKernelName"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("/private/tmp/bh_terminal_debug_pipeline_specialization"),
    )
    parser.add_argument("--timeout-seconds", type=float, default=30.0)
    parser.add_argument("--width", type=int, default=8)
    parser.add_argument("--height", type=int, default=6)
    args = parser.parse_args()

    binary = args.binary.resolve()
    metallib = binary.parent / "default.metallib"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise FileNotFoundError(f"Release renderer missing or not executable: {binary}")
    if not metallib.is_file():
        raise FileNotFoundError(f"executable-adjacent Metal library missing: {metallib}")
    if args.width <= 0 or args.height <= 0:
        raise ValueError("width and height must be positive")

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    full_image = out_dir / "full_gpu.ppm"
    file_image = out_dir / "file_intermediate.ppm"
    linear = out_dir / "file_intermediate.linear32f32"
    pixels = args.width * args.height

    base = [
        str(binary),
        "--width", str(args.width),
        "--height", str(args.height),
        "--preset", "fast",
        "--metric", "schwarzschild",
        "--spin", "0",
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
        "--maxSteps", "1",
        "--h", "0.02",
        "--teff-model", "nt",
        "--trace-hdr-direct", "off",
        "--realism-debug", "ray-terminal-diagnostics",
    ]
    full = run_case(
        "full_gpu",
        base + ["--output", str(full_image)],
        out_dir,
        args.timeout_seconds,
    )
    file_path = run_case(
        "file_intermediate",
        base
        + [
            "--linear32-intermediate",
            "--linear32-out", str(linear),
            "--output", str(file_image),
        ],
        out_dir,
        args.timeout_seconds,
    )

    full_meta_path = Path(str(full_image) + ".physics.json")
    file_meta_path = Path(str(linear) + ".json")
    required_outputs = [full_image, file_image, linear, full_meta_path, file_meta_path]
    outputs_exist = all(path.is_file() for path in required_outputs)
    full_meta = load_terminal_meta(full_meta_path) if full_meta_path.is_file() else {}
    file_meta = load_terminal_meta(file_meta_path) if file_meta_path.is_file() else {}
    image_equal = outputs_exist and full_image.read_bytes() == file_image.read_bytes()
    expected_counts = {
        "adaptiveRejectLimit": 0,
        "diskHit": 0,
        "horizonCapture": 0,
        "invalidState": 0,
        "outerEscape": 0,
        "stepLimit": pixels,
        "unset": 0,
    }

    def specialization_ok(case: dict[str, Any]) -> bool:
        output = case["output"]
        return (
            case["exitCode"] == 0
            and not case["timedOut"]
            and "pipeline-policy scientificLinear=true" in output
            and "pipeline-start composeBHScientificLinear" in output
            and "pipeline-done composeBHScientificLinear" in output
            and "pipeline-start composeBH\n" not in output
        )

    def diagnostic_meta_ok(meta: dict[str, Any]) -> bool:
        return (
            meta.get("expected") == pixels
            and meta.get("counts") == expected_counts
            and meta.get("complete") is False
            and meta.get("exemption") == "ray-terminal-debug-only"
            and meta.get("scope") == "collision64-host-scan-one-primary-ray-per-pixel-v1"
            and meta.get("consistencyFailures") == 0
            and meta.get("metalLibrarySHA256") == sha256(metallib)
        )

    gates = {
        "abiValidation": subprocess.run(
            [str(binary), "--validate-packed-abi"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            check=False,
            timeout=args.timeout_seconds,
        ).returncode == 0,
        "fullGPUUsesBoundedScientificSpecialization": specialization_ok(full),
        "fileIntermediateUsesBoundedScientificSpecialization": specialization_ok(file_path),
        "allOutputsExist": outputs_exist,
        "fullGPUAndFileIntermediateImagesByteEqual": image_equal,
        "fullGPUDiagnosticLedgerExplicitlyNonPromotable": diagnostic_meta_ok(full_meta),
        "fileIntermediateDiagnosticLedgerExplicitlyNonPromotable": diagnostic_meta_ok(file_meta),
    }
    passed = all(gates.values())
    report = {
        "schema": "terminal-debug-pipeline-specialization-validation-v1",
        "verdict": "PASS-SCOPED / FAIL-PROMOTION" if passed else "FAIL",
        "scope": (
            "Terminal-status debug maps only: bounded pipeline startup, exact terminal "
            "bookkeeping, and display-path equivalence. Deliberately incomplete rays are "
            "diagnostic-only and cannot support a scientific image claim."
        ),
        "binary": {"path": str(binary), "sha256": sha256(binary)},
        "metallib": {"path": str(metallib), "sha256": sha256(metallib)},
        "renderSetupSourceSHA256": sha256(
            ROOT / "Blackhole/Sources/Render/Core/RenderSetup.swift"
        ),
        "dimensions": {"width": args.width, "height": args.height, "rays": pixels},
        "timeoutSeconds": args.timeout_seconds,
        "gates": gates,
        "cases": {
            "fullGPU": {k: v for k, v in full.items() if k != "output"},
            "fileIntermediate": {k: v for k, v in file_path.items() if k != "output"},
        },
        "terminalMetadata": {"fullGPU": full_meta, "fileIntermediate": file_meta},
        "artifacts": {
            "fullGPUImage": str(full_image),
            "fileIntermediateImage": str(file_image),
            "linear32": str(linear),
            "imageSHA256": sha256(full_image) if full_image.is_file() else None,
        },
        "remainingRisks": [
            "This gate validates a diagnostic compose specialization, not geodesic accuracy.",
            "Metal compiler cache state is platform-dependent; the timeout is a regression bound, not a universal latency guarantee.",
        ],
    }
    report_path = out_dir / "validation.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verdict": report["verdict"], "report": str(report_path), "gates": gates}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
