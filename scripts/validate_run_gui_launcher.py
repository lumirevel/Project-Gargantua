#!/usr/bin/env python3
"""Build the direct SwiftUI launcher and probe its real MRI command planner.

This is an infrastructure gate, not a physics validation.  It exercises the
same nine Swift sources as the GargantuaLauncher Xcode target without opening a
GUI window, then compiles a tiny @main probe against the production
LauncherModels/RenderCommandPlanner sources.  The probe emits one argv element
per line (the same unambiguous format used by BH_PRINT_CMD).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "tools/GargantuaLauncher"
RUN_GUI = LAUNCHER / "run_gui.sh"
PBXPROJ = ROOT / "Blackhole.xcodeproj/project.pbxproj"
OUT = Path("/private/tmp/bh_run_gui_launcher_validation_v2")

EXPECTED_SOURCES = [
    LAUNCHER / "LauncherModels.swift",
    LAUNCHER / "Preview/PreviewCameraState.swift",
    LAUNCHER / "Preview/PreviewRenderSettings.swift",
    LAUNCHER / "Preview/PreviewServer.swift",
    LAUNCHER / "Preview/InteractivePreviewViewport.swift",
    LAUNCHER / "ProcessLogCapture.swift",
    LAUNCHER / "RenderCommandPlanner.swift",
    LAUNCHER / "LauncherExecution.swift",
    LAUNCHER / "GargantuaLauncher.swift",
]

PROBE_SOURCE = r'''import Foundation

@main
struct MRIPlannerProbe {
    static func main() throws {
        let manifest = LauncherOptionsManifest.load()
        guard let source = manifest.sourceModels.first(where: {
            $0.id == "mri-shearing-box-disk-v1"
        }) else {
            throw NSError(domain: "MRIPlannerProbe", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "MRI source missing from manifest"])
        }
        var inputs = RenderCommandInputs(
            source: source,
            blackHoleMetric: .kerr,
            spin: 0.6,
            observerMode: .eye,
            renderIntentID: "rendered",
            quality: .preview,
            aspect: .hd,
            customWidth: 1536,
            customHeight: 864,
            outputWidth: 1536,
            outputHeight: 864,
            ssaa: .one,
            noBuild: true,
            rayBundleMode: .off,
            rayBundleJacobianStrength: 1.0,
            rayBundleFootprintClamp: 6.0,
            useCustomCamera: true,
            camX: 0.0,
            camY: -18.0,
            camZ: 5.54,
            fov: 58.0,
            roll: 0.0,
            exposureProgram: .manual,
            exposureEV: 0.0,
            enableColorGrade: false,
            allowExperimentalCinematicControls: false,
            enableCinematicEffects: false,
            enableDepthOfField: false,
            flareStrength: 0.2,
            diffractionStrength: 0.02,
            fNumber: 4.0,
            iso: 100.0,
            shutter: "1/60",
            focusDepth: 20.0,
            motionBlurSamples: 1,
            motionBlurTimeLapse: 1.0,
            cameraPhotonNoise: .auto,
            cameraPhotonScale: 1.0,
            psfSigma: 0.0,
            readNoise: 0.0,
            shotNoise: 0.0,
            eyePhotometric: .auto,
            useEyeND: false,
            eyeND: 4.0,
            useEyeAdaptation: false,
            eyeAdaptation: 2000.0,
            diskHDF5Path: "",
            outputPath: "/private/tmp/gargantua_gui_probe_final.png",
            taaSamples: 1
        )
        let root = ProjectPaths.repositoryRoot
        inputs.mriSourceBinding = MRICommandSourceBinding(
            selectedSourcePath: root
                .appendingPathComponent("data/mri/shearing_box_snapshot.h5").path,
            validatedSourceSHA256: String(repeating: "0", count: 64),
            currentSourceSHA256: String(repeating: "0", count: 64),
            runIdentitySHA256: nil,
            atlasFirstFrame: __MRI_FIRST_FRAME__,
            atlasManifest: __MRI_MANIFEST__,
            trustedBootstrap: true,
            validatedArtifactFingerprint: String(repeating: "f", count: 64),
            currentArtifactFingerprint: String(repeating: "f", count: 64)
        )
        let plan = RenderCommandPlanner.previewPlan(
            for: inputs,
            width: 144,
            height: 81,
            output: "/private/tmp/gargantua_gui_probe_preview.ppm"
        )
        for argument in [plan.executablePath] + plan.arguments {
            print(argument)
        }
    }
}
'''


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(
    command: list[str],
    *,
    log: Path,
    env: dict[str, str] | None = None,
    timeout: float = 300.0,
) -> tuple[subprocess.CompletedProcess[str], float]:
    started = time.monotonic()
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=timeout,
    )
    elapsed = time.monotonic() - started
    log.write_text(result.stdout, encoding="utf-8")
    return result, elapsed


def has_pair(argv: list[str], key: str, value: str) -> bool:
    return any(
        argv[index] == key and index + 1 < len(argv) and argv[index + 1] == value
        for index in range(len(argv))
    )


def xcrun_value(*arguments: str) -> str:
    return subprocess.check_output(
        ["xcrun", *arguments],
        cwd=ROOT,
        text=True,
    ).strip()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--skip-xcodebuild",
        action="store_true",
        help="Skip the independent GargantuaLauncher Release Xcode build.",
    )
    args = parser.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    failures: list[str] = []
    checks: dict[str, bool] = {}
    timings: dict[str, float] = {}
    commands: dict[str, list[str]] = {}

    all_sources = sorted(LAUNCHER.rglob("*.swift"))
    checks["launcherHasExactlyNineSwiftSources"] = len(all_sources) == 9
    checks["expectedSourceSetMatchesFilesystem"] = set(all_sources) == set(EXPECTED_SOURCES)
    script_text = RUN_GUI.read_text(encoding="utf-8")
    checks["runGuiListsEverySourceExactlyOnce"] = all(
        script_text.count(str(path.relative_to(ROOT))) == 1 for path in EXPECTED_SOURCES
    )
    pbx_text = PBXPROJ.read_text(encoding="utf-8")
    source_phases = re.findall(
        r"/\* Sources \*/ = \{.*?files = \((.*?)\);.*?\n\s*\};",
        pbx_text,
        flags=re.DOTALL,
    )
    launcher_phase = next(
        (phase for phase in source_phases if "GargantuaLauncher.swift in Sources" in phase),
        "",
    )
    # PBX comments are presentation-only and Xcode may preserve either the
    # basename (``LauncherModels.swift``) or its repository-relative path
    # (``tools/GargantuaLauncher/LauncherModels.swift``).  Compare normalized
    # basenames so a harmless comment canonicalization cannot make the target
    # source-set gate fail while the compiled file references are unchanged.
    xcode_source_names = [
        Path(value).name
        for value in re.findall(r"/\* ([^*]+\.swift) in Sources \*/", launcher_phase)
    ]
    checks["xcodeTargetSourceSetMatches"] = (
        len(xcode_source_names) == 9
        and set(xcode_source_names) == {path.name for path in EXPECTED_SOURCES}
    )
    checks["compileOnlyModeIsExplicit"] = "--compile-only" in script_text and "COMPILE_ONLY" in script_text

    direct_build = OUT / "direct_build"
    direct_env = os.environ.copy()
    direct_env["BH_LAUNCHER_BUILD_DIR"] = str(direct_build)
    direct_command = [str(RUN_GUI), "--compile-only"]
    commands["directCompile"] = direct_command
    try:
        direct, timings["directCompileSeconds"] = run(
            direct_command,
            log=OUT / "direct_compile.log",
            env=direct_env,
            timeout=180.0,
        )
        checks["directCompileExitZero"] = direct.returncode == 0
    except subprocess.TimeoutExpired as error:
        checks["directCompileExitZero"] = False
        (OUT / "direct_compile.log").write_text(str(error), encoding="utf-8")
    direct_binary = direct_build / "GargantuaLauncher"
    checks["directBinaryExists"] = direct_binary.is_file() and os.access(direct_binary, os.X_OK)

    xcode_binary: Path | None = None
    if args.skip_xcodebuild:
        checks["xcodeReleaseBuildSkippedByRequest"] = True
    else:
        xcode_derived = OUT / "xcode_derived"
        xcode_command = [
            "xcodebuild",
            "-project", str(ROOT / "Blackhole.xcodeproj"),
            "-scheme", "GargantuaLauncher",
            "-configuration", "Release",
            "-derivedDataPath", str(xcode_derived),
            "CODE_SIGNING_ALLOWED=NO",
            "build",
        ]
        commands["xcodeReleaseBuild"] = xcode_command
        try:
            xcode, timings["xcodeReleaseBuildSeconds"] = run(
                xcode_command,
                log=OUT / "xcode_release_build.log",
                timeout=600.0,
            )
            checks["xcodeReleaseBuildExitZero"] = xcode.returncode == 0
        except subprocess.TimeoutExpired as error:
            checks["xcodeReleaseBuildExitZero"] = False
            (OUT / "xcode_release_build.log").write_text(str(error), encoding="utf-8")
        app_binary = (
            xcode_derived
            / "Build/Products/Release/GargantuaLauncher.app/Contents/MacOS/GargantuaLauncher"
        )
        xcode_binary = app_binary if app_binary.is_file() and os.access(app_binary, os.X_OK) else None
        checks["xcodeReleaseBinaryExists"] = xcode_binary is not None

    manifest = ROOT / "data/mri/atlas_stack/manifest.json"
    manifest_json: dict[str, Any] = (
        json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else {}
    )
    frames = manifest_json.get("frames", [])
    first_frame = (
        (manifest.parent / frames[0]["path"]).resolve()
        if frames and isinstance(frames[0], dict) and frames[0].get("path")
        else None
    )
    probe_source = OUT / "MRIPlannerProbe.swift"
    resolved_probe_source = (
        PROBE_SOURCE
        .replace(
            "__MRI_FIRST_FRAME__",
            json.dumps(str(first_frame) if first_frame is not None else "", ensure_ascii=False),
        )
        .replace(
            "__MRI_MANIFEST__",
            json.dumps(str(manifest.resolve()), ensure_ascii=False),
        )
    )
    probe_source.write_text(resolved_probe_source, encoding="utf-8")
    probe_binary = OUT / "MRIPlannerProbe"
    swiftc = xcrun_value("--find", "swiftc")
    macos_sdk = xcrun_value("--sdk", "macosx", "--show-sdk-path")
    probe_compile_command = [
        swiftc, "-sdk", macos_sdk, "-parse-as-library",
        str(LAUNCHER / "LauncherModels.swift"),
        str(LAUNCHER / "RenderCommandPlanner.swift"),
        str(probe_source),
        "-o", str(probe_binary),
    ]
    commands["plannerProbeCompile"] = probe_compile_command
    try:
        probe_compile, timings["plannerProbeCompileSeconds"] = run(
            probe_compile_command,
            log=OUT / "planner_probe_compile.log",
            timeout=180.0,
        )
        checks["plannerProbeCompileExitZero"] = probe_compile.returncode == 0
    except subprocess.TimeoutExpired as error:
        checks["plannerProbeCompileExitZero"] = False
        (OUT / "planner_probe_compile.log").write_text(str(error), encoding="utf-8")

    argv: list[str] = []
    if probe_binary.is_file():
        probe_env = os.environ.copy()
        probe_env["BH_PROJECT_ROOT"] = str(ROOT)
        commands["plannerProbeRun"] = [str(probe_binary)]
        try:
            probe, timings["plannerProbeRunSeconds"] = run(
                [str(probe_binary)],
                log=OUT / "planner_argv.txt",
                env=probe_env,
                timeout=30.0,
            )
            checks["plannerProbeRunExitZero"] = probe.returncode == 0
            argv = [line for line in probe.stdout.splitlines() if line]
        except subprocess.TimeoutExpired as error:
            checks["plannerProbeRunExitZero"] = False
            (OUT / "planner_argv.txt").write_text(str(error), encoding="utf-8")
    else:
        checks["plannerProbeRunExitZero"] = False

    checks["plannerUsesPipeline"] = bool(argv) and Path(argv[0]).resolve() == (ROOT / "Blackhole/run_pipeline.sh").resolve()
    checks["plannerKeepsMRISource"] = has_pair(argv, "--source-model", "mri-shearing-box-disk-v1")
    checks["plannerKeepsSourceOwnedProfile"] = has_pair(argv, "--realism-profile", "mri-shearing-box-data-v1")
    checks["plannerBindsValidatedAtlasStack"] = manifest.is_file() and has_pair(argv, "--disk-atlas-stack", str(manifest.resolve()))
    checks["plannerBindsFirstAtlasFrame"] = first_frame is not None and has_pair(argv, "--disk-atlas", str(first_frame))
    checks["plannerKeepsBoundedMRIPreviewEnvelope"] = has_pair(argv, "--maxSteps", "1600") and has_pair(argv, "--h", "0.02")
    checks["plannerKeepsEyeObserver"] = has_pair(argv, "--presentation", "eye") and has_pair(argv, "--camera-model", "eye")
    profile_values = [argv[index + 1] for index, token in enumerate(argv[:-1]) if token == "--realism-profile"]
    checks["observerDoesNotReplaceMRIProfile"] = profile_values == ["mri-shearing-box-data-v1"]

    autoprepare_command = ["python3", str(ROOT / "scripts/validate_gui_mri_autoprepare_contract.py")]
    commands["mriAutoPrepareContract"] = autoprepare_command
    try:
        autoprepare, timings["mriAutoPrepareContractSeconds"] = run(
            autoprepare_command,
            log=OUT / "mri_autoprepare_contract.log",
            timeout=60.0,
        )
        checks["mriAutoPrepareContractPasses"] = autoprepare.returncode == 0
    except subprocess.TimeoutExpired as error:
        checks["mriAutoPrepareContractPasses"] = False
        (OUT / "mri_autoprepare_contract.log").write_text(str(error), encoding="utf-8")

    for name, passed in checks.items():
        if not passed:
            failures.append(name)

    artifacts: dict[str, dict[str, Any]] = {}
    for path in [
        Path(__file__),
        RUN_GUI,
        PBXPROJ,
        *EXPECTED_SOURCES,
        direct_binary,
        xcode_binary,
        probe_binary,
        OUT / "direct_compile.log",
        OUT / "xcode_release_build.log",
        OUT / "planner_probe_compile.log",
        OUT / "planner_argv.txt",
        OUT / "mri_autoprepare_contract.log",
        manifest if manifest.is_file() else None,
    ]:
        if path is not None and path.is_file():
            artifacts[str(path)] = {"sha256": sha256(path), "bytes": path.stat().st_size}

    report = {
        "status": "PASS-SCOPED" if not failures else "FAIL",
        "passed": not failures,
        "scientificPromotion": False,
        "scope": "GargantuaLauncher direct/Xcode build parity and MRI planner/autoprepare plumbing only",
        "sourceCount": len(all_sources),
        "checks": checks,
        "failures": failures,
        "commands": commands,
        "timings": timings,
        "plannerArgv": argv,
        "artifacts": artifacts,
        "remainingRisks": [
            "Compile-only validation does not exercise user gestures, AppKit window-server behavior, or a long MRI Play session.",
            "This gate verifies command/HDF5 plumbing; it is not evidence that local shearing-box diagnostics provide global MRI morphology or radiative T_eff.",
        ],
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "plannerArgv"}, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
