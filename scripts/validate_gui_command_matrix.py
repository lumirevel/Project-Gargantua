#!/usr/bin/env python3
"""Validate the GUI source/observer/render-intent command matrix.

The SwiftUI launcher is a thin CLI command generator. This script keeps the
matrix contract explicit without launching the app: source options come from the
GUI manifest, observer/render intents are checked against the presentation
contract, and RAW-like audit commands must explicitly disable camera effects.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from gargantua_gui_contract import (
    COMMAND_MATRIX_MODES,
    RAW_LIKE_ARGS,
    command_for,
    has_pair,
    intrinsic_source_realism_profile,
    launcher_sources_text,
    load_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_gui_command_matrix.json")
SWIFT_OUT = Path(tempfile.mkdtemp(prefix="bh_gui_command_matrix_swift_", dir="/private/tmp"))

LEGACY_TRANSLATED_PROFILE_SNAPSHOT: dict[tuple[str, str], list[str]] = {
    ("legacy-perlin", "eye"): ["physical"],
    ("legacy-perlin", "raw-like"): [],
    ("legacy-perlin", "rendered"): ["observational"],
    ("legacy-perlin", "cinematic"): ["cinematic"],
    ("legacy-perlin-classic", "eye"): ["physical"],
    ("legacy-perlin-classic", "raw-like"): [],
    ("legacy-perlin-classic", "rendered"): ["observational"],
    ("legacy-perlin-classic", "cinematic"): ["cinematic"],
    ("legacy-perlin-ec7", "eye"): ["physical"],
    ("legacy-perlin-ec7", "raw-like"): [],
    ("legacy-perlin-ec7", "rendered"): ["observational"],
    ("legacy-perlin-ec7", "cinematic"): ["cinematic"],
    ("legacy-bh-finish-grmhd", "eye"): ["physical"],
    ("legacy-bh-finish-grmhd", "raw-like"): ["physical"],
    ("legacy-bh-finish-grmhd", "rendered"): ["observational"],
    ("legacy-bh-finish-grmhd", "cinematic"): ["cinematic"],
    ("legacy-thin-disk-preset-default", "eye"): ["physical"],
    ("legacy-thin-disk-preset-default", "raw-like"): ["physical-flow"],
    ("legacy-thin-disk-preset-default", "rendered"): ["observational"],
    ("legacy-thin-disk-preset-default", "cinematic"): ["cinematic"],
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_argv(args: list[str]) -> str:
    return hashlib.sha256("\0".join(args).encode("utf-8")).hexdigest()


def profile_values(args: list[str]) -> list[str]:
    return [
        args[index + 1]
        for index, token in enumerate(args[:-1])
        if token == "--realism-profile"
    ]


def expected_profiles(source: dict[str, Any], mode: str) -> list[str]:
    source_profile = intrinsic_source_realism_profile(source)
    if source_profile:
        return [source_profile]
    return {
        "eye": ["physical"],
        "raw-like": [],
        "rendered": ["observational"],
        "cinematic": ["cinematic"],
    }[mode]


def expected_translated_profiles(source: dict[str, Any], mode: str) -> list[str]:
    if source.get("status") == "legacy":
        return LEGACY_TRANSLATED_PROFILE_SNAPSHOT[(str(source["id"]), mode)]
    return expected_profiles(source, mode)


def translation_profiles_match(source: dict[str, Any], mode: str, values: list[str]) -> bool:
    return values == expected_translated_profiles(source, mode)


def active_mri_bootstrap_stack() -> tuple[Path, dict[str, Any]]:
    """Build a tiny active-contract stack outside the repository.

    The checked-out bootstrap atlas is a generated cache and can legitimately
    carry an older builder hash after contract work. A command-planner test must
    bind a freshly validated artifact without rewriting or committing that
    large cache.
    """
    output = SWIFT_OUT / "active_mri_bootstrap_stack"
    shutil.rmtree(output, ignore_errors=True)
    sources = sorted((ROOT / "data/mri/snapshots").glob("*.h5"))
    if len(sources) < 2:
        raise RuntimeError("active MRI command fixture requires at least two bootstrap snapshots")
    builder = ROOT / "Blackhole/scripts/build_shearing_box_atlas_stack.py"
    python_candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        sys.executable,
    ]
    python = next(
        (
            candidate
            for candidate in python_candidates
            if candidate
            and Path(candidate).is_file()
            and subprocess.run(
                [candidate, "-c", "import numpy, h5py"],
                cwd="/private/tmp",
                text=True,
                capture_output=True,
            ).returncode == 0
        ),
        "",
    )
    if not python:
        raise RuntimeError("active MRI command fixture requires Python with numpy+h5py")
    command = [
        python,
        str(builder),
        "--output-dir",
        str(output),
        "--width",
        "16",
        "--height",
        "8",
    ]
    for source in sources:
        command.extend(["--input", str(source)])
    result = subprocess.run(
        command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "active MRI command fixture failed:\n"
            + (result.stdout + result.stderr)[-4000:]
        )
    manifest_path = output / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["preparationStatus"] = {
        "previewReady": True,
        "scientificPromotion": False,
        "morphologyArtifactGuardPassed": True,
        "arbitraryNoiseInjected": False,
        "scientificLabel": manifest["scientificLabel"],
        "radiativePhotosphere": False,
        "simulationInitialPerturbation": manifest[
            "simulationInitialPerturbation"
        ],
    }
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return manifest_path, {
        "command": command,
        "returnCode": result.returncode,
        "stdoutTail": result.stdout[-2000:],
        "stderrTail": result.stderr[-2000:],
        "manifest": str(manifest_path),
    }


def swift_planner_matrix() -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Compile and execute the production Swift planner for every manifest row."""
    SWIFT_OUT.mkdir(parents=True, exist_ok=True)
    try:
        mri_manifest, mri_fixture_diagnostics = active_mri_bootstrap_stack()
    except (OSError, RuntimeError, json.JSONDecodeError) as error:
        return [], {"mriFixtureError": str(error)}, [
            "active MRI command-matrix fixture failed"
        ]
    try:
        mri_manifest_json = json.loads(mri_manifest.read_text(encoding="utf-8"))
        mri_frames = mri_manifest_json["frames"]
        mri_first_frame = (mri_manifest.parent / mri_frames[0]["path"]).resolve()
    except (OSError, json.JSONDecodeError, KeyError, IndexError, TypeError):
        mri_first_frame = Path("")
    harness = SWIFT_OUT / "PlannerMatrixHarness.swift"
    harness_source = r'''
import Foundation

@main
struct PlannerMatrixHarness {
    static func inputs(source: SourceModelOption, mode: String) -> RenderCommandInputs {
        let observer: ObserverMode = mode == "eye" ? .eye : .camera
        let intent = mode == "eye" ? "rendered" : mode
        let safeID = source.id.replacingOccurrences(of: "/", with: "_")
        var result = RenderCommandInputs(
            source: source,
            blackHoleMetric: .kerr,
            spin: 0.6,
            observerMode: observer,
            renderIntentID: intent,
            quality: .preview,
            aspect: .custom,
            customWidth: 64,
            customHeight: 64,
            outputWidth: 64,
            outputHeight: 64,
            ssaa: .one,
            noBuild: true,
            rayBundleMode: .off,
            rayBundleJacobianStrength: 1.0,
            rayBundleFootprintClamp: 1.0,
            useCustomCamera: false,
            camX: 0.0,
            camY: -30.0,
            camZ: 12.0,
            fov: 32.0,
            roll: 0.0,
            exposureProgram: .manual,
            exposureEV: 0.0,
            enableColorGrade: false,
            allowExperimentalCinematicControls: false,
            enableCinematicEffects: false,
            enableDepthOfField: false,
            flareStrength: 0.0,
            diffractionStrength: 0.02,
            fNumber: 4.0,
            iso: 100.0,
            shutter: "1/60",
            focusDepth: 0.0,
            motionBlurSamples: 1,
            motionBlurTimeLapse: 0.0,
            cameraPhotonNoise: .auto,
            cameraPhotonScale: 1.0,
            psfSigma: 0.0,
            readNoise: 0.0,
            shotNoise: 0.0,
            eyePhotometric: .auto,
            useEyeND: false,
            eyeND: 0.0,
            useEyeAdaptation: false,
            eyeAdaptation: 0.0,
            diskHDF5Path: "",
            outputPath: "/private/tmp/gargantua_gui_swift_\(safeID)_\(mode).png",
            taaSamples: 1
        )
        if source.id == "mri-shearing-box-disk-v1" {
            let root = ProjectPaths.repositoryRoot
            result.mriSourceBinding = MRICommandSourceBinding(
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
        }
        return result
    }

    static func main() throws {
        let manifest = LauncherOptionsManifest.load()
        let modes = ["eye", "raw-like", "rendered", "cinematic"]
        var rows: [[String: Any]] = []
        for source in manifest.sourceModels {
            for mode in modes {
                let plan = RenderCommandPlanner.plan(for: inputs(source: source, mode: mode))
                rows.append([
                    "source": source.id,
                    "status": source.status,
                    "mode": mode,
                    "args": plan.arguments,
                    "admissionError": plan.admissionError.map { $0 as Any } ?? NSNull(),
                ])
            }
        }
        let payload: [String: Any] = ["rows": rows]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
'''
    harness_source = (
        harness_source
        .replace("__MRI_FIRST_FRAME__", json.dumps(str(mri_first_frame), ensure_ascii=False))
        .replace("__MRI_MANIFEST__", json.dumps(str(mri_manifest.resolve()), ensure_ascii=False))
    )
    harness.write_text(harness_source, encoding="utf-8")
    binary = SWIFT_OUT / "planner_matrix_harness"
    compile_command = [
        "xcrun",
        "swiftc",
        str(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"),
        str(ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift"),
        str(harness),
        "-o",
        str(binary),
    ]
    compile_result = subprocess.run(
        compile_command,
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=120,
    )
    diagnostics: dict[str, Any] = {
        "compileReturnCode": compile_result.returncode,
        "compileCommand": compile_command,
        "compileStderrTail": compile_result.stderr[-4000:],
        "harnessSHA256": sha256_file(harness),
        "launcherModelsSHA256": sha256_file(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"),
        "renderCommandPlannerSHA256": sha256_file(ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift"),
        "binary": str(binary),
        "mriFixture": mri_fixture_diagnostics,
    }
    if compile_result.returncode != 0:
        return [], diagnostics, ["Swift RenderCommandPlanner harness failed to compile"]
    env = os.environ.copy()
    env["BH_PROJECT_ROOT"] = str(ROOT)
    run = subprocess.run(
        [str(binary)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=60,
    )
    diagnostics.update(
        {
            "runCommand": [str(binary)],
            "runReturnCode": run.returncode,
            "runStderrTail": run.stderr[-4000:],
            "binarySHA256": sha256_file(binary),
        }
    )
    if run.returncode != 0:
        return [], diagnostics, ["Swift RenderCommandPlanner harness failed at runtime"]
    try:
        payload = json.loads(run.stdout)
        swift_rows = payload["rows"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return [], diagnostics, ["Swift RenderCommandPlanner harness emitted invalid JSON"]
    return swift_rows, diagnostics, []


def validate_swift_rows(
    swift_rows: list[dict[str, Any]],
    source_by_id: dict[str, dict[str, Any]],
) -> list[str]:
    failures: list[str] = []
    expected_keys = {
        (source_id, mode)
        for source_id in source_by_id
        for mode in COMMAND_MATRIX_MODES
    }
    actual_keys = {(row.get("source"), row.get("mode")) for row in swift_rows}
    if len(swift_rows) != len(expected_keys) or actual_keys != expected_keys:
        failures.append(
            f"Swift planner expected {len(expected_keys)} unique rows, got {len(swift_rows)}"
        )
    for row in swift_rows:
        source_id = str(row.get("source"))
        mode = str(row.get("mode"))
        source = source_by_id.get(source_id)
        args = row.get("args")
        if source is None or mode not in COMMAND_MATRIX_MODES or not isinstance(args, list):
            failures.append(f"Swift planner emitted malformed row: {source_id} {mode}")
            continue
        if row.get("admissionError") is not None:
            failures.append(
                f"Swift planner {source_id} {mode}: unexpected admission error "
                f"{row.get('admissionError')!r}"
            )
        values = profile_values([str(value) for value in args])
        expected = expected_profiles(source, mode)
        if values != expected:
            failures.append(
                f"Swift planner {source_id} {mode}: expected profiles {expected!r}, got {values!r}"
            )
        source_profile = intrinsic_source_realism_profile(source)
        if source_profile:
            try:
                profile_index = args.index("--realism-profile")
                presentation_index = args.index("--presentation")
            except ValueError:
                pass
            else:
                if profile_index > presentation_index:
                    failures.append(
                        f"Swift planner {source_id} {mode}: source profile is bound after observer intent"
                    )
        if source.get("status") == "legacy" and "--source-model" in args:
            failures.append(f"Swift planner {source_id} {mode}: legacy row uses --source-model")
        if source.get("status") != "legacy" and not has_pair(args, "--source-model", source_id):
            failures.append(f"Swift planner {source_id} {mode}: public source id is not bound")
        if source_id == "mri-shearing-box-disk-v1":
            if "--disk-hdf5" in args:
                failures.append(f"Swift planner {source_id} {mode}: raw HDF5 reached renderer argv")
            if "--disk-atlas" not in args or "--disk-atlas-stack" not in args:
                failures.append(
                    f"Swift planner {source_id} {mode}: admitted MRI bootstrap lacks atlas binding"
                )
    return failures


def create_translation_fixture_product_pair(
    derived_data: Path,
) -> tuple[dict[str, Any], list[str]]:
    """Create a non-rendering Release pair through the production manifest writer.

    The pipeline's no-build resolver deliberately accepts only a complete,
    source-current renderer product pair.  A BH_PRINT_CMD translation test must
    satisfy that same contract; omitting or hand-forging the manifest would make
    the test exercise a weaker path than the GUI uses.  This fixture therefore
    permits only the verifier's build-contract query and rejects every render
    invocation.  BH_PRINT_CMD exits before it can invoke the fixture as a
    renderer.
    """
    product_dir = derived_data / "Build/Products/Release"
    product_dir.mkdir(parents=True, exist_ok=True)
    binary = product_dir / "Blackhole"
    metallib = product_dir / "default.metallib"
    manifest = product_dir / "renderer_product_pair_v1.json"
    manifest_writer = ROOT / "scripts/write_renderer_product_pair_manifest.sh"
    manifest_temp = SWIFT_OUT / "fixture-manifest-temp"
    manifest_temp.mkdir(parents=True, exist_ok=True)

    binary.write_text(
        r'''#!/bin/sh
set -eu
if [ "$#" -ne 1 ] || [ "$1" != "--print-build-contract" ]; then
  echo "error: GUI command-translation fixture cannot render" >&2
  exit 64
fi
manifest="$(/usr/bin/dirname "$0")/renderer_product_pair_v1.json"
manifest_sha256="$(/usr/bin/shasum -a 256 "$manifest" | /usr/bin/awk '{print $1}')"
printf '{"schema":"blackhole-renderer-build-contract-v3","packedABIValidated":true,"productPairManifestSHA256":"%s"}\n' "$manifest_sha256"
''',
        encoding="utf-8",
    )
    binary.chmod(0o755)
    metallib.write_bytes(
        b"BH_PRINT_CMD contract fixture; no Metal code and never renderer-executed\n"
    )

    env = os.environ.copy()
    env.update(
        {
            "TARGET_BUILD_DIR": str(product_dir),
            "EXECUTABLE_NAME": binary.name,
            "EXECUTABLE_PATH": binary.name,
            "MTL_FAST_MATH": "NO",
            "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "",
            "SRCROOT": str(ROOT),
            "TEMP_DIR": str(manifest_temp),
        }
    )
    write_result = subprocess.run(
        ["bash", str(manifest_writer)],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        timeout=30,
    )
    diagnostics: dict[str, Any] = {
        "fixturePolicy": "contract-query-only; BH_PRINT_CMD never renderer-executes fixture",
        "manifestWriter": str(manifest_writer),
        "manifestWriterSHA256": sha256_file(manifest_writer),
        "manifestWriterReturnCode": write_result.returncode,
        "manifestWriterStderrTail": write_result.stderr[-4000:],
    }
    if write_result.returncode != 0:
        return diagnostics, [
            "production renderer product-pair manifest writer rejected the translation fixture"
        ]
    if not manifest.is_file() or manifest.stat().st_size == 0:
        return diagnostics, [
            f"production manifest writer did not emit a product-pair manifest: {manifest}"
        ]
    diagnostics.update(
        {
            "rendererProductPairManifest": str(manifest),
            "rendererProductPairManifestSHA256": sha256_file(manifest),
        }
    )
    return diagnostics, []


def pipeline_translation_matrix(
    swift_rows: list[dict[str, Any]],
    source_by_id: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Run every Swift-planned argv through production BH_PRINT_CMD translation."""
    failures: list[str] = []
    translated: list[dict[str, Any]] = []
    requested_dd = os.environ.get("BH_GUI_MATRIX_DERIVED_DATA_PATH", "").strip()
    if requested_dd:
        derived_data = Path(requested_dd)
        product_kind = "caller-supplied-renderer-product"
        fixture_diagnostics: dict[str, Any] = {}
    else:
        derived_data = SWIFT_OUT / "fixture-derived-data"
        fixture_diagnostics, fixture_failures = create_translation_fixture_product_pair(
            derived_data
        )
        if fixture_failures:
            return [], {
                "derivedData": str(derived_data),
                "productKind": "contract-query-only-command-translation-fixture",
                **fixture_diagnostics,
            }, fixture_failures
        product_kind = "contract-query-only-command-translation-fixture"
    product_dir = derived_data / "Build/Products/Release"
    renderer_binary = product_dir / "Blackhole"
    metallib = product_dir / "default.metallib"
    pair_manifest = product_dir / "renderer_product_pair_v1.json"
    if not renderer_binary.is_file() or not os.access(renderer_binary, os.X_OK):
        return [], {"derivedData": str(derived_data), "productKind": product_kind}, [
            f"BH_PRINT_CMD renderer binary is missing: {renderer_binary}"
        ]
    if not metallib.is_file() or metallib.stat().st_size == 0:
        return [], {"derivedData": str(derived_data), "productKind": product_kind}, [
            f"BH_PRINT_CMD metallib is missing or empty: {metallib}"
        ]
    if not pair_manifest.is_file() or pair_manifest.stat().st_size == 0:
        return [], {"derivedData": str(derived_data), "productKind": product_kind}, [
            f"BH_PRINT_CMD product-pair manifest is missing or empty: {pair_manifest}"
        ]

    python_candidates = [
        os.environ.get("BH_PYTHON", ""),
        str(Path.home() / "opt/anaconda3/bin/python3"),
        sys.executable,
        "/usr/bin/python3",
    ]
    hdf5_python = ""
    for candidate in python_candidates:
        if not candidate or not Path(candidate).is_file():
            continue
        probe = subprocess.run(
            [candidate, "-c", "import numpy, h5py"],
            cwd="/private/tmp",
            text=True,
            capture_output=True,
        )
        if probe.returncode == 0:
            hdf5_python = candidate
            break
    if not hdf5_python:
        return [], {"derivedData": str(derived_data), "productKind": product_kind}, [
            "no Python runtime with importable numpy+h5py for BH_PRINT_CMD preprocessing"
        ]

    for index, row in enumerate(swift_rows):
        source_id = str(row["source"])
        mode = str(row["mode"])
        source = source_by_id[source_id]
        command_file = SWIFT_OUT / f"translated_{index:02d}.argv"
        env = os.environ.copy()
        env.update(
            {
                "BH_PROJECT_ROOT": str(ROOT),
                "BH_DERIVED_DATA_PATH": str(derived_data),
                "BH_PRINT_CMD": str(command_file),
                "BH_PYTHON": hdf5_python,
            }
        )
        run = subprocess.run(
            ["bash", str(ROOT / "Blackhole/run_pipeline.sh"), *map(str, row["args"])],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=30,
        )
        emitted: list[str] = []
        if run.returncode == 0 and command_file.is_file():
            emitted = command_file.read_text(encoding="utf-8").splitlines()
        values = profile_values(emitted)
        expected = expected_profiles(source, mode)
        expected_translated = expected_translated_profiles(source, mode)
        profile_contract_ok = translation_profiles_match(source, mode, values)
        row_ok = run.returncode == 0 and profile_contract_ok
        translated.append(
            {
                "source": source_id,
                "mode": mode,
                "returnCode": run.returncode,
                "expectedProfiles": expected,
                "expectedTranslatedProfiles": expected_translated,
                "resolvedProfiles": values,
                "passed": row_ok,
                "pipelineCommand": [
                    "bash",
                    str(ROOT / "Blackhole/run_pipeline.sh"),
                    *map(str, row["args"]),
                ],
                "plannedArgvSHA256": sha256_argv([str(value) for value in row["args"]]),
                "translatedArgvSHA256": sha256_argv(emitted),
                "translatedArgvPath": str(command_file),
                "stderrTail": run.stderr[-1000:],
            }
        )
        if run.returncode != 0:
            failures.append(
                f"BH_PRINT_CMD {source_id} {mode}: pipeline translation exited {run.returncode}"
            )
        elif not profile_contract_ok:
            failures.append(
                f"BH_PRINT_CMD {source_id} {mode}: invalid translated profiles {values!r}; "
                f"expected translated snapshot {expected_translated!r}"
            )

    legacy_snapshot_rows = [
        {
            "source": source_id,
            "mode": mode,
            "expectedProfiles": profiles,
        }
        for (source_id, mode), profiles in sorted(LEGACY_TRANSLATED_PROFILE_SNAPSHOT.items())
    ]
    negative_source = source_by_id["legacy-bh-finish-grmhd"]
    negative_values = ["cinematic"]
    legacy_negative_control = {
        "source": negative_source["id"],
        "mode": "raw-like",
        "expectedProfiles": expected_translated_profiles(negative_source, "raw-like"),
        "mutatedProfiles": negative_values,
        "detected": not translation_profiles_match(
            negative_source,
            "raw-like",
            negative_values,
        ),
    }
    if not legacy_negative_control["detected"]:
        failures.append("legacy translated-profile snapshot negative control was not detected")
    diagnostics = {
        "derivedData": str(derived_data),
        "productKind": product_kind,
        "rendererBinary": str(renderer_binary),
        "rendererBinarySHA256": sha256_file(renderer_binary),
        "metallib": str(metallib),
        "metallibSHA256": sha256_file(metallib),
        "rendererProductPairManifest": str(pair_manifest),
        "rendererProductPairManifestSHA256": sha256_file(pair_manifest),
        "runPipelineSHA256": sha256_file(ROOT / "Blackhole/run_pipeline.sh"),
        "hdf5Python": hdf5_python,
        "hdf5PythonSHA256": sha256_file(Path(hdf5_python)),
        "rowCount": len(translated),
        "legacySnapshotRowCount": len(legacy_snapshot_rows),
        "legacyTranslatedProfileSnapshot": legacy_snapshot_rows,
        "legacySnapshotNegativeControl": legacy_negative_control,
        **fixture_diagnostics,
    }
    return translated, diagnostics, failures


def main() -> None:
    manifest = load_manifest()
    launcher = launcher_sources_text()
    failures: list[str] = []
    rows: list[dict[str, Any]] = []

    source_models = manifest["sourceModels"]
    modes = COMMAND_MATRIX_MODES
    source_isolation_ids = {
        "canonical-visible-disk-v1",
        "physics-constrained-cinematic-disk-v1",
        "thin-disk-visible-reference",
    }
    source_isolation_rows = 0
    for source in source_models:
        for mode in modes:
            args = command_for(source, mode)
            row = {"source": source["id"], "status": source["status"], "mode": mode, "args": args}
            rows.append(row)

            if source["status"] == "legacy":
                if "--source-model" in args:
                    failures.append(f"{source['id']} {mode}: legacy source must not use --source-model")
                if "--disk-model" not in args and "--science-regime" not in args:
                    failures.append(f"{source['id']} {mode}: legacy source must use --disk-model or --science-regime")
                if "--science-regime" in args and not has_pair(args, "--science-regime", source["id"]):
                    failures.append(f"{source['id']} {mode}: legacy science-regime source must pass its id")
            else:
                if not has_pair(args, "--source-model", source["id"]):
                    failures.append(f"{source['id']} {mode}: public source must use --source-model <id>")
                source_profile = intrinsic_source_realism_profile(source)
                resolved_profile_values = [
                    args[index + 1]
                    for index, token in enumerate(args[:-1])
                    if token == "--realism-profile"
                ]
                if resolved_profile_values != [source_profile]:
                    failures.append(
                        f"{source['id']} {mode}: source-owned profile {source_profile!r} "
                        f"must appear exactly once, got {resolved_profile_values!r}"
                    )
                if source["id"] in source_isolation_ids:
                    source_isolation_rows += 1

            if source.get("requiresDiskHDF5"):
                default_hdf5 = source.get("defaultDiskHDF5", "")
                if not default_hdf5:
                    failures.append(f"{source['id']} {mode}: data-backed source must define defaultDiskHDF5")
                if source["id"] == "mri-shearing-box-disk-v1":
                    if "--disk-hdf5" in args:
                        failures.append(
                            f"{source['id']} {mode}: MRI raw HDF5 must stop at atlas preflight"
                        )
                elif not has_pair(args, "--disk-hdf5", default_hdf5):
                    failures.append(f"{source['id']} {mode}: data-backed source must include --disk-hdf5")

            if mode == "eye":
                if not has_pair(args, "--presentation", "eye") or not has_pair(args, "--camera-model", "eye"):
                    failures.append(f"{source['id']} eye: missing eye presentation/model")
                if "--camera-flare" in args or "--camera-dof-strength" in args:
                    failures.append(f"{source['id']} eye: must not expose camera effects")
            elif mode == "raw-like":
                for key, value in [
                    ("--presentation", "camera-raw"),
                    ("--camera-model", "legacy"),
                    ("--camera-profile", "ideal"),
                    ("--look", "linear"),
                    ("--exposure-mode", "fixed"),
                    ("--camera-psf-sigma", "0"),
                    ("--camera-read-noise", "0"),
                    ("--camera-shot-noise", "0"),
                    ("--camera-flare", "0"),
                    ("--camera-dof-strength", "0"),
                    ("--background", "off"),
                    ("--hdr-out", "/private/tmp/gargantua_gui_render.png.raw.linear32f32"),
                    ("--camera-raw-out", "/private/tmp/gargantua_gui_render.png.bayer-rggb-f32.raw"),
                ]:
                    if not has_pair(args, key, value):
                        failures.append(f"{source['id']} raw-like: missing {key} {value}")
                if "--hdr-intermediate" not in args:
                    failures.append(f"{source['id']} raw-like: missing --hdr-intermediate")
            elif mode == "rendered":
                if not has_pair(args, "--presentation", "camera-rendered"):
                    failures.append(f"{source['id']} rendered: missing camera-rendered presentation")
                if has_pair(args, "--realism-profile", "cinematic"):
                    failures.append(f"{source['id']} rendered: must not use cinematic realism profile")
                for key, value in [
                    ("--exposure-mode", "photographic"),
                    ("--camera-f-number", "4"),
                    ("--camera-shutter", "1/60"),
                    ("--camera-iso", "100"),
                    ("--photographic-calibration", "photometric"),
                    ("--camera-diffraction", "0.02"),
                    ("--camera-photon-noise", "auto"),
                ]:
                    if not has_pair(args, key, value):
                        failures.append(f"{source['id']} rendered: missing {key} {value}")
            elif mode == "cinematic":
                if not has_pair(args, "--presentation", "cinema"):
                    failures.append(f"{source['id']} cinematic: missing cinema presentation")
                for key, value in [
                    ("--exposure-mode", "photographic"),
                    ("--camera-profile", "cinema-digital"),
                    ("--camera-aperture-blades", "7"),
                    ("--camera-diffraction", "0.02"),
                    ("--camera-photon-noise", "auto"),
                ]:
                    if not has_pair(args, key, value):
                        failures.append(f"{source['id']} cinematic: missing {key} {value}")

    if source_isolation_rows != 12:
        failures.append(f"expected 12 canonical/PCD/thin-reference source-isolation rows, got {source_isolation_rows}")

    for token in RAW_LIKE_ARGS:
        if token in [
            "/private/tmp/gargantua_gui_render.png.raw.linear32f32",
            "/private/tmp/gargantua_gui_render.png.bayer-rggb-f32.raw",
        ]:
            continue
        if token not in launcher:
            failures.append(f"GargantuaLauncher sources raw-like path missing token {token}")

    for token in [
        "requiresDiskHDF5",
        "defaultDiskHDF5",
        "resolvedSourceDataPath",
        "sourceDataReady",
        "prepareMRIPreviewData",
        "Prepare Athena++ Preview Dataset",
        "preparedMRIAtlasStack",
        "preparedMRIAtlasStack(sourceDataPath:",
        "globalFourierPhaseSurrogateApplied",
        "globalShearWindingApplied",
        "axisymmetric-local-moments-v1",
        "no local-box spatial phase is mapped",
        "--disk-atlas-stack",
        "renderAtlasTime",
        "toggleMRIAnimation",
        "mriAnimationCyclesPerSecond",
        "pendingAtlasTime = nil",
        "Renderer stopped:",
        "--disk-hdf5",
        "chooseDiskHDF5",
        "BlackHolePanel",
        "BlackHoleMetric",
        "--metric",
        "schwarzschild",
        "rawBufferPath",
        ".raw.linear32f32",
        "sensorRawBufferPath",
        ".bayer-rggb-f32.raw",
        "--ssaa",
        "--ray-bundle",
        "--camX",
        "--fov",
        "CameraExposureProgram",
        "--eye-nd",
        "--camera-diffraction",
        "--camera-photon-noise",
        "InteractivePreviewPanel",
        "PreviewServer",
        "ResultPanel",
        "previewPipelineInvocation",
        "previewPixelSize",
        "isPreviewRendering",
        "previewReconfigGeneration",
        "intrinsicSourceRealismProfile",
        "intrinsicRealismProfile",
        "canReconfigure(setupToken:",
        "UUID().uuidString",
        "workUnits",
        "ProgressView",
    ]:
        if token not in launcher:
            failures.append(f"GargantuaLauncher sources data-backed source path missing token {token}")

    source_by_id = {source["id"]: source for source in source_models}
    expected_legacy_snapshot_keys = {
        (source["id"], mode)
        for source in source_models
        if source.get("status") == "legacy"
        for mode in COMMAND_MATRIX_MODES
    }
    if set(LEGACY_TRANSLATED_PROFILE_SNAPSHOT) != expected_legacy_snapshot_keys:
        failures.append(
            "legacy translated-profile snapshot must cover exactly every legacy source×mode row"
        )
    swift_rows, swift_diagnostics, swift_failures = swift_planner_matrix()
    failures.extend(swift_failures)
    if not swift_failures:
        failures.extend(validate_swift_rows(swift_rows, source_by_id))
        translated_rows, translation_diagnostics, translation_failures = pipeline_translation_matrix(
            swift_rows,
            source_by_id,
        )
        failures.extend(translation_failures)
    else:
        translated_rows = []
        translation_diagnostics = {"rowCount": 0, "skipped": True}

    report = {
        "passed": not failures,
        "source_count": len(source_models),
        "mode_count": len(modes),
        "matrix_rows": len(rows),
        "modes": modes,
        "source_isolation_rows": source_isolation_rows,
        "swift_planner_rows": len(swift_rows),
        "swiftPlannerDiagnostics": swift_diagnostics,
        "pipeline_translation_rows": len(translated_rows),
        "pipelineTranslationDiagnostics": translation_diagnostics,
        "failures": failures,
        "rows": rows,
        "swiftPlannerRows": swift_rows,
        "pipelineTranslationRows": translated_rows,
    }
    report_tmp = OUT.with_name(f".{OUT.name}.{os.getpid()}.tmp")
    report_tmp.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    report_tmp.replace(OUT)
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in {"rows", "swiftPlannerRows", "pipelineTranslationRows"}
            },
            indent=2,
            sort_keys=True,
        )
    )
    print(f"report={OUT}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
