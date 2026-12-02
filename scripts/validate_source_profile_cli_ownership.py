#!/usr/bin/env python3
"""Validate that observer intent cannot select an intrinsic source profile.

The validator compiles a host-only harness from the production Swift sources.
It stops after ``ParamsBuilder`` and therefore needs neither Metal execution nor
a renderer product pair.  Presentation, camera, and inclination are swept while
the source arguments remain fixed.  The resolved source profile and the packed
source/material suffix must remain invariant.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
VISUAL = ROOT / "Blackhole/Sources/Params/ParamsBuilderVisual.swift"
GUI_CONTRACT = ROOT / "scripts/gargantua_gui_contract.py"
DEFAULT_REPORT = Path(
    "/private/tmp/bh_source_profile_cli_ownership.json"
)

HARNESS_SOURCE = r"""
import CryptoKit
import Foundation

func sha256Hex(_ data: Data) -> String {
    SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
}

do {
    try validatePackedParamsABIOrThrow()
    let logical = CLI.parse(arguments: CommandLine.arguments)
    var built = ParamsBuilder.build(from: logical)
    guard let config = built.resolvedConfig, var packed = built.packedParams else {
        throw NSError(
            domain: "Blackhole.SourceProfileOwnershipHarness",
            code: 1,
            userInfo: [NSLocalizedDescriptionKey: "ParamsBuilder returned no render state"]
        )
    }
    guard let sourceOffset = MemoryLayout<PackedParams>.offset(
        of: \PackedParams.diskFlowTime
    ) else {
        throw NSError(
            domain: "Blackhole.SourceProfileOwnershipHarness",
            code: 2,
            userInfo: [NSLocalizedDescriptionKey: "missing diskFlowTime offset"]
        )
    }
    let sourceData = withUnsafeBytes(of: &packed) {
        Data($0[sourceOffset..<MemoryLayout<PackedParams>.size])
    }
    let result: [String: Any] = [
        "realismProfile": config.realismProfileName,
        "realismProfileID": config.realismProfileID,
        "presentation": config.presentationModeName,
        "cameraModel": config.cameraModelName,
        "cameraProfile": config.cameraProfileName,
        "sourcePackedOffset": sourceOffset,
        "sourcePackedByteCount": sourceData.count,
        "sourcePackedSHA256": sha256Hex(sourceData),
        "packedSize": MemoryLayout<PackedParams>.size,
        "packedStride": MemoryLayout<PackedParams>.stride,
    ]
    let data = try JSONSerialization.data(
        withJSONObject: result,
        options: [.sortedKeys]
    )
    print(String(decoding: data, as: UTF8.self))
} catch {
    FileHandle.standardError.write(Data("error: \(error)\n".utf8))
    exit(3)
}
"""

PRESENTATIONS = (
    ("scientific", "legacy", "ideal", (0.0, -25.0, 8.0)),
    ("eye", "eye", "ideal", (0.0, -15.0, 20.0)),
    ("camera-raw", "legacy", "ideal", (12.0, -30.0, 25.0)),
    ("camera-rendered", "cinematic", "full-frame", (-8.0, -40.0, 12.0)),
    ("cinema", "cinematic", "cinema-digital", (20.0, -30.0, 18.0)),
)


def run(
    command: list[str],
    *,
    cwd: Path = ROOT,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_harness(directory: Path) -> tuple[Path, list[str]]:
    sdk_result = run(["xcrun", "--sdk", "macosx", "--show-sdk-path"])
    swiftc_result = run(["xcrun", "--sdk", "macosx", "--find", "swiftc"])
    if sdk_result.returncode or swiftc_result.returncode:
        raise RuntimeError(
            "failed to resolve the active Xcode Swift toolchain: "
            f"{sdk_result.stderr}{swiftc_result.stderr}"
        )
    sdk = sdk_result.stdout.strip()
    swiftc = swiftc_result.stdout.strip()
    harness = directory / "main.swift"
    harness.write_text(HARNESS_SOURCE, encoding="utf-8")
    binary = directory / "source-profile-ownership-harness"
    sources = sorted(
        str(path)
        for path in (ROOT / "Blackhole/Sources").rglob("*.swift")
    )
    command = [
        swiftc,
        "-sdk",
        sdk,
        "-target",
        "arm64-apple-macosx15.0",
        "-Onone",
        "-whole-module-optimization",
        "-num-threads",
        str(max(1, min(8, os.cpu_count() or 1))),
        "-module-cache-path",
        str(directory / "module-cache"),
        *sources,
        str(harness),
        "-framework",
        "Foundation",
        "-framework",
        "Metal",
        "-framework",
        "Security",
        "-o",
        str(binary),
    ]
    result = run(command, timeout=900)
    if result.returncode:
        raise RuntimeError(
            "host harness compilation failed\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return binary, command


def base_arguments(
    presentation: str,
    camera_model: str,
    camera_profile: str,
    camera: tuple[float, float, float],
) -> list[str]:
    return [
        "--width", "2",
        "--height", "2",
        "--maxSteps", "2",
        "--metric", "schwarzschild",
        "--spin", "0",
        "--camX", str(camera[0]),
        "--camY", str(camera[1]),
        "--camZ", str(camera[2]),
        "--disk-mode", "thin",
        "--disk-physics", "thin",
        "--disk-model", "flow",
        "--presentation-mode", presentation,
        "--camera-model", camera_model,
        "--camera-profile", camera_profile,
        "--look", "linear",
        "--dither", "0",
        "--camera-photon-noise", "off",
        "--motion-blur-samples", "1",
        "--motion-blur-shutter", "0",
        "--background", "off",
    ]


def run_matrix(
    binary: Path,
    *,
    profile: str | None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for presentation, model, camera_profile, camera in PRESENTATIONS:
        arguments = base_arguments(
            presentation,
            model,
            camera_profile,
            camera,
        )
        if profile is not None:
            arguments += ["--realism-profile", profile]
        result = run([str(binary), *arguments])
        if result.returncode:
            raise RuntimeError(
                f"harness failed for {presentation}: {result.stderr}"
            )
        lines = [
            line for line in result.stdout.splitlines()
            if line.startswith("{")
        ]
        if len(lines) != 1:
            raise RuntimeError(
                f"expected one JSON row for {presentation}, got {result.stdout!r}"
            )
        row = json.loads(lines[0])
        row["cameraPositionRs"] = list(camera)
        rows.append(row)
    return rows


def gui_ownership_failures() -> tuple[list[str], int]:
    sys.path.insert(0, str(ROOT / "scripts"))
    from gargantua_gui_contract import (  # noqa: PLC0415
        COMMAND_MATRIX_MODES,
        command_for,
        intrinsic_source_realism_profile,
        load_manifest,
    )

    failures: list[str] = []
    checked = 0
    for source in load_manifest()["sourceModels"]:
        expected = intrinsic_source_realism_profile(source)
        if source.get("status") == "legacy":
            continue
        if expected is None:
            failures.append(
                f"{source.get('id')}: missing intrinsicRealismProfile"
            )
            continue
        for mode in COMMAND_MATRIX_MODES:
            args = command_for(source, mode)
            actual = [
                args[index + 1]
                for index, token in enumerate(args[:-1])
                if token == "--realism-profile"
            ]
            checked += 1
            if actual != [expected]:
                failures.append(
                    f"{source.get('id')} {mode}: "
                    f"expected {[expected]!r}, got {actual!r}"
                )
    return failures, checked


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT)
    args = parser.parse_args()

    visual_text = VISUAL.read_text(encoding="utf-8")
    static_failures: list[str] = []
    required = (
        'let realismProfileName = stringArg(\n'
        '            "--realism-profile",\n'
        '            default: "off"\n'
        "        ).lowercased()"
    )
    if required not in visual_text:
        static_failures.append(
            "direct CLI realism profile does not have the explicit off default"
        )
    profile_start = visual_text.find("let realismProfileName")
    profile_end = visual_text.find("let realismProfileID", profile_start)
    profile_block = visual_text[profile_start:profile_end]
    if "presentationModeID" in profile_block or "composeLookID" in profile_block:
        static_failures.append(
            "direct CLI source-profile default still consumes observer intent"
        )

    gui_failures, gui_rows = gui_ownership_failures()
    compile_command: list[str] = []
    default_rows: list[dict[str, Any]] = []
    explicit_rows: list[dict[str, Any]] = []
    runtime_failures: list[str] = []
    with tempfile.TemporaryDirectory(
        prefix="bh_source_profile_cli_ownership_",
        dir="/private/tmp",
    ) as temp:
        try:
            binary, compile_command = compile_harness(Path(temp))
            default_rows = run_matrix(binary, profile=None)
            explicit_rows = run_matrix(
                binary,
                profile="canonical-visible-disk-v1",
            )
        except Exception as error:  # preserve a structured failure report
            runtime_failures.append(str(error))

    if default_rows:
        if {row["realismProfile"] for row in default_rows} != {"off"}:
            runtime_failures.append(
                "profile-omitted observer sweep did not resolve uniformly to off"
            )
        if {row["realismProfileID"] for row in default_rows} != {0}:
            runtime_failures.append(
                "profile-omitted observer sweep did not resolve uniformly to ID 0"
            )
        if len({row["sourcePackedSHA256"] for row in default_rows}) != 1:
            runtime_failures.append(
                "profile-omitted observer sweep changed packed source/material bytes"
            )
    if explicit_rows:
        if {
            row["realismProfile"] for row in explicit_rows
        } != {"canonical-visible-disk-v1"}:
            runtime_failures.append(
                "explicit source profile changed across observer sweep"
            )
        if {row["realismProfileID"] for row in explicit_rows} != {5}:
            runtime_failures.append(
                "explicit source profile ID changed across observer sweep"
            )
        if len({row["sourcePackedSHA256"] for row in explicit_rows}) != 1:
            runtime_failures.append(
                "explicit-profile observer sweep changed packed source/material bytes"
            )

    failures = static_failures + gui_failures + runtime_failures
    report = {
        "schema": "blackhole-source-profile-cli-ownership-v1",
        "status": "PASS" if not failures else "FAIL",
        "passed": not failures,
        "scientificPromotionPassed": False,
        "contract": (
            "presentation, camera model/profile, and inclination must not "
            "select or mutate intrinsic source profile/material state"
        ),
        "defaultProfileSweep": default_rows,
        "explicitProfileSweep": explicit_rows,
        "guiSourceOwnershipRowsChecked": gui_rows,
        "abiChanged": False,
        "inputs": {
            str(VISUAL): sha256(VISUAL),
            str(GUI_CONTRACT): sha256(GUI_CONTRACT),
        },
        "compileCommand": compile_command,
        "failures": failures,
        "limitations": [
            "This is a host ParamsBuilder/ABI test; it does not execute Metal.",
            "Legacy source rows without intrinsicRealismProfile remain outside "
            "the public source-manifest ownership assertion.",
            "This ticket removes observer ownership only; it does not promote "
            "profiles 5/6 or MRI data to scientific calibration.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={args.output}")
    raise SystemExit(0 if not failures else 1)


if __name__ == "__main__":
    main()
