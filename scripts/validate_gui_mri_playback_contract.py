#!/usr/bin/env python3
"""Validate fail-closed MRI diagnostic playback in the SwiftUI launcher."""
from __future__ import annotations

import json
import hashlib
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = Path("/private/tmp/bh_gui_mri_playback_contract")
sys.path.insert(0, str(ROOT / "scripts"))
from swift_toolchain import swift_compile_prefix  # noqa: E402


def section(text: str, start: str, end: str) -> str:
    return text.split(start, 1)[1].split(end, 1)[0]


def active_bootstrap_fixture(name: str) -> Path:
    fixture_root = OUT / name
    (fixture_root / "Blackhole/scripts").mkdir(parents=True)
    (fixture_root / "docs/realism").mkdir(parents=True)
    (fixture_root / "data/mri").mkdir(parents=True)
    shutil.copy2(
        ROOT / "Blackhole/run_pipeline.sh",
        fixture_root / "Blackhole/run_pipeline.sh",
    )
    for builder in (
        "build_shearing_box_atlas.py",
        "build_shearing_box_atlas_stack.py",
        "mri_scientific_identity.py",
    ):
        shutil.copy2(
            ROOT / "Blackhole/scripts" / builder,
            fixture_root / "Blackhole/scripts" / builder,
        )
    shutil.copy2(
        ROOT / "docs/realism/gui_option_manifest_v1.json",
        fixture_root / "docs/realism/gui_option_manifest_v1.json",
    )
    sources = sorted((ROOT / "data/mri/snapshots").glob("*.h5"))
    python = Path.home() / "opt/anaconda3/bin/python3"
    command = [
        str(python if python.exists() else Path(sys.executable)),
        str(ROOT / "Blackhole/scripts/build_shearing_box_atlas_stack.py"),
        "--output-dir",
        str(fixture_root / "data/mri/atlas_stack"),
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
    )
    if result.returncode != 0:
        raise RuntimeError(result.stdout + result.stderr)
    manifest_path = fixture_root / "data/mri/atlas_stack/manifest.json"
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
    return fixture_root


def main() -> None:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    execution = (ROOT / "tools/GargantuaLauncher/LauncherExecution.swift").read_text(encoding="utf-8")
    models = (ROOT / "tools/GargantuaLauncher/LauncherModels.swift").read_text(encoding="utf-8")
    preview = (ROOT / "tools/GargantuaLauncher/Preview/PreviewServer.swift").read_text(encoding="utf-8")
    ui = (ROOT / "tools/GargantuaLauncher/GargantuaLauncher.swift").read_text(encoding="utf-8")

    set_phase = section(execution, "func setMRITimePhase", "func toggleMRIAnimation")
    stop = section(execution, "private func stopMRIAnimation", "func revealOutput")
    fetch = section(execution, "nonisolated static func fetchServeCommand", "private func previewSize")
    server_time = section(preview, "func renderAtlasTime", "/// Apply an interpreter-only change")

    checks = {
        "producerCadenceAtLeast20Hz": "1.0 / 30.0" in execution,
        "descriptorCarriesMeasuredActivity": "_validatedAxisymmetricActivityLevel" in models,
        "descriptorReadsAtlasActivityChannel": (
            "let y = channel(1)" in models
            and "raw.loadUnaligned" in models
            and "for byteOffset in stride(from: 0, to: raw.count, by: 16)" in models
        ),
        "radiativeGateRequiresPhotosphereAndTeff": (
            'sourceClass == "external-shearing-box"' in models
            and 'mappingContract == "axisymmetric-local-moments-v1"' in models
            and "radiativePhotosphere" in models
            and "temperatureIsTeff" in models
            and "temperatureUnits?.trimmingCharacters" in models
        ),
        "phaseInterpolatesDiagnosticLocally": "playback?.sample(at: mriTimePhase)" in set_phase,
        "phaseHasExactlyOneRendererTimeCall": set_phase.count("renderAtlasTime") == 1,
        "phaseRendererCallIsRadiativeGated": (
            set_phase.find("if playback?.rendersTemporalRadiance == true")
            < set_phase.find("renderAtlasTime")
        ),
        "serverRejectsUncertifiedTimeRender": (
            "certifiedRadiativeTeff" in server_time
            and "guard certifiedRadiativeTeff" in server_time
        ),
        "bootstrapDoesNotSettleRender": (
            "preparedMRIPlayback()?.rendersTemporalRadiance == true" in stop
        ),
        "uiStatesDiagnosticImageAndNTTeffAreFixed": (
            "Diagnostic playback — statistics change; image morphology / NT T_eff fixed" in execution
            and "Text(model.mriPlaybackModeLabel)" in ui
            and "Play is working when the diagnostic changes while the image stays fixed" in ui
        ),
        "playStatusSeparatesDiagnosticFromRadiative": (
            "MRI Play is working: diagnostic statistics change with time; image morphology and analytic NT T_eff stay fixed." in execution
            and "MRI Play: certified radiative T_eff at fast preview resolution" in execution
        ),
        "radiativePlayUsesFastPreviewResolution": (
            "sendPreview(width: previewQuality.fastWidth, fast: true)" in execution
            and execution.count("sendPreview(width: previewQuality.fastWidth, fast: true)") >= 2
            and "ladderActive = false" in execution
        ),
        "radiativePauseRefinesAfterMatchingSettledFrame": (
            "mriSettleTargetPhase = mriTimePhase" in stop
            and "onAtlasTimeApplied" in execution
            and "abs(target - phase) <= 1.0e-12" in execution
            and "self.refinePreview()" in execution
        ),
        "serverBindsResponsesToRequestSequence": (
            "shouldPublishFrame" in preview
            and "frameSequence == sentSequence" in preview
            and "sentSequence = seq" in preview
            and "frameSequence == 0" in preview
        ),
        "serverValidatesSequenceBeforePublishingPixels": (
            preview.find("guard Self.shouldPublishFrame")
            < preview.find("let frameLoaded = loadFrame()")
        ),
        "serverRejectsStaleErrorsBeforeInvalidation": (
            "shouldInvalidateFrameForError" in preview
            and preview.find("guard Self.shouldInvalidateFrameForError")
            < preview.find('onFrameInvalidated?("renderer request failed")')
        ),
        "serverAndModelClearFailedFrameEvidence": (
            'onFrameInvalidated?("renderer request failed")' in preview
            and 'onFrameInvalidated?("renderer frame was missing or unreadable")' in preview
            and "previewServer.onFrameInvalidated" in execution
            and "self.invalidatePreviewFrameEvidence()" in execution
            and "try? FileManager.default.removeItem(atPath: previewOutputPath)" in execution
        ),
        "uiDisplaysMeasuredMaxwellStress": "normalized max(-BₓBᵧ, 0)" in ui,
        "preparationCapturesOutput": "ProcessLogCapture.run(process)" in fetch,
        "preparationDoesNotDiscardOutput": "FileHandle.nullDevice" not in fetch,
        "preparationSurfacesDiagnostic": "PreviewCommandResult" in fetch,
        "staleProductPairRetriesWithBuild": (
            'output.contains("current cached renderer product triplet not found")' in fetch
            and 'output.contains("renderer product triplet is missing, stale, or content-mismatched")' in fetch
            and 'invocation.arguments.contains("--no-build")' in fetch
            and 'invocation.arguments.filter { $0 != "--no-build" }' in fetch
        ),
        "productPairRetryRemainsNarrow": (
            "result.terminationStatus != 0" in fetch
            and "staleProductPair" in fetch
            and fetch.count("result = try run(arguments: rebuildingArguments)") == 1
        ),
        "warmupDeadlineIsConsumed": (
            "Date() >= self.firstFrameDeadline" in preview
            and "still pending (Metal warm-up or a stall)" in preview
        ),
        "previewProductPathUsesSingleResolver": (
            "ProjectPaths.previewRendererDerivedDataPath()" in execution
            and execution.count(
                "ProjectPaths.previewRendererDerivedDataPath"
            ) == 2
            and '"/tmp/BlackholeDD_preview_fast/Build/Products/PreviewRelease/Blackhole"'
            not in execution
        ),
    }

    protocol_harness = OUT / "PreviewProtocolHarness.swift"
    protocol_harness.write_text(
        r'''
import Foundation

@main
struct PreviewProtocolHarness {
    static func main() throws {
        let publishCases: [(Int?, Int?, Bool)] = [
            (0, nil, true),
            (0, 1, false),
            (1, 1, true),
            (1, 2, false),
            (nil, nil, false),
            (nil, 1, false),
        ]
        let invalidateCases: [(Int?, Int?, Bool)] = [
            (nil, nil, true),
            (nil, 1, true),
            (1, 1, true),
            (0, 1, false),
            (2, 1, false),
            (1, nil, false),
        ]
        let publishPassed = publishCases.allSatisfy {
            PreviewServer.shouldPublishFrame(
                frameSequence: $0.0,
                sentSequence: $0.1
            ) == $0.2
        }
        let invalidationPassed = invalidateCases.allSatisfy {
            PreviewServer.shouldInvalidateFrameForError(
                errorSequence: $0.0,
                sentSequence: $0.1
            ) == $0.2
        }
        let payload: [String: Any] = [
            "passed": publishPassed && invalidationPassed,
            "publishTruthTablePassed": publishPassed,
            "errorInvalidationTruthTablePassed": invalidationPassed,
            "publishCaseCount": publishCases.count,
            "errorCaseCount": invalidateCases.count,
        ]
        let data = try JSONSerialization.data(
            withJSONObject: payload,
            options: [.prettyPrinted, .sortedKeys]
        )
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
        if payload["passed"] as? Bool != true { exit(1) }
    }
}
''',
        encoding="utf-8",
    )
    swift_prefix, swift_env = swift_compile_prefix()
    protocol_executable = OUT / "preview_protocol_harness"
    protocol_compile_result = subprocess.run(
        [
            *swift_prefix,
            str(ROOT / "tools/GargantuaLauncher/Preview/PreviewServer.swift"),
            str(protocol_harness),
            "-o", str(protocol_executable),
        ],
        cwd=ROOT,
        env=swift_env,
        text=True,
        capture_output=True,
    )
    protocol_runtime: dict[str, object] = {}
    protocol_runtime_stderr = ""
    if protocol_compile_result.returncode == 0:
        protocol_run_result = subprocess.run(
            [str(protocol_executable)],
            cwd=ROOT,
            env=os.environ.copy(),
            text=True,
            capture_output=True,
            timeout=30,
        )
        protocol_runtime_stderr = protocol_run_result.stderr[-2000:]
        try:
            protocol_runtime = json.loads(protocol_run_result.stdout)
        except json.JSONDecodeError:
            protocol_runtime = {}
        checks["swiftPreviewProtocolHarnessPassed"] = (
            protocol_run_result.returncode == 0
            and protocol_runtime.get("passed") is True
        )
    else:
        checks["swiftPreviewProtocolHarnessPassed"] = False

    harness = OUT / "Harness.swift"
    harness.write_text(
        r'''
import Foundation

@main
struct Harness {
    static func main() throws {
        guard let stack = ProjectPaths.preparedMRIAtlasStack() else {
            throw NSError(domain: "MRIPlaybackHarness", code: 1,
                          userInfo: [NSLocalizedDescriptionKey: "validated stack missing"])
        }
        guard stack.mode == .diagnosticStaticRadiance,
              !stack.rendersTemporalRadiance,
              stack.frames.count >= 5 else {
            throw NSError(domain: "MRIPlaybackHarness", code: 2,
                          userInfo: [NSLocalizedDescriptionKey: "bootstrap was not fail-closed"])
        }
        guard let artifactAdmission = stack.artifactAdmission else {
            throw NSError(domain: "MRIPlaybackHarness", code: 20,
                          userInfo: [NSLocalizedDescriptionKey: "artifact admission missing"])
        }
        let manifestMatches = artifactAdmission.manifest?.path == stack.manifest
        let atlasMatches = artifactAdmission.atlas.path == stack.firstFrame
        let stampCurrent = ProjectPaths.mriArtifactAdmissionIsCurrent(
            artifactAdmission
        )
        let shaCurrent = ProjectPaths.mriArtifactAdmissionIsCurrent(
            artifactAdmission,
            verifySHA256: true
        )
        guard manifestMatches, atlasMatches, stampCurrent, shaCurrent else {
            throw NSError(
                domain: "MRIPlaybackHarness",
                code: 20,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "artifact admission stale: manifest=\(manifestMatches), atlas=\(atlasMatches), stamp=\(stampCurrent), sha=\(shaCurrent), admittedManifest=\(artifactAdmission.manifest?.path ?? "nil"), descriptorManifest=\(stack.manifest), admittedAtlas=\(artifactAdmission.atlas.path), descriptorAtlas=\(stack.firstFrame)"
                ]
            )
        }
        if let mutation = ProcessInfo.processInfo.environment[
            "MRI_ARTIFACT_ADMISSION_MUTATION"
        ] {
            let target: URL
            var appendMutation = false
            switch mutation {
            case "same-source-manifest-replacement":
                target = URL(fileURLWithPath: stack.manifest)
            case "same-source-atlas-replacement":
                target = URL(fileURLWithPath: stack.firstFrame)
            case "dependent-sidecar-replacement":
                guard let sidecar = artifactAdmission.dependentArtifacts.first(
                    where: { $0.path.hasSuffix(".json") }
                ) else {
                    throw NSError(domain: "MRIPlaybackHarness", code: 21)
                }
                target = URL(fileURLWithPath: sidecar.path)
            case "atlas-builder-edit":
                target = URL(fileURLWithPath: artifactAdmission.atlasBuilder.path)
                appendMutation = true
            case "stack-builder-edit":
                target = URL(fileURLWithPath: artifactAdmission.stackBuilder.path)
                appendMutation = true
            case "identity-validator-edit":
                target = URL(
                    fileURLWithPath: artifactAdmission.identityValidator.path
                )
                appendMutation = true
            default:
                throw NSError(domain: "MRIPlaybackHarness", code: 22)
            }
            var bytes = try Data(contentsOf: target)
            if appendMutation {
                bytes.append(Data("\n# admission-staleness-negative-control\n".utf8))
            }
            try bytes.write(to: target, options: [.atomic])
            let rejected = !ProjectPaths.mriArtifactAdmissionIsCurrent(
                artifactAdmission
            )
            let payload: [String: Any] = [
                "passed": rejected,
                "mutation": mutation,
                "sourceSHAUnchanged": true,
                "artifactFingerprint": artifactAdmission.token,
            ]
            let data = try JSONSerialization.data(
                withJSONObject: payload,
                options: [.prettyPrinted, .sortedKeys]
            )
            FileHandle.standardOutput.write(data)
            FileHandle.standardOutput.write(Data("\n".utf8))
            if !rejected { exit(1) }
            return
        }
        guard let mid = stack.sample(at: 0.125) else {
            throw NSError(domain: "MRIPlaybackHarness", code: 3)
        }
        let expectedActivity = 0.5 * (stack.frames[0].activity + stack.frames[1].activity)
        let interpolationPassed = abs(mid.orbit - 8.5) <= 1.0e-12
            && abs(mid.activity - expectedActivity) <= 1.0e-12

        let radiative = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "external-shearing-box",
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: true,
            temperatureIsTeff: true,
            temperatureUnits: "K",
            frames: stack.frames
        )
        let mixedA = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "external-shearing-box",
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: true,
            temperatureIsTeff: false,
            temperatureUnits: "K",
            frames: stack.frames
        )
        let mixedB = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "external-shearing-box",
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: false,
            temperatureIsTeff: true,
            temperatureUnits: "K",
            frames: stack.frames
        )
        let bootstrapClaimingRadiative = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "bootstrap-athena-strat",
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: true,
            temperatureIsTeff: true,
            temperatureUnits: "K",
            frames: stack.frames
        )
        let missingUnits = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "external-shearing-box",
            mappingContract: "axisymmetric-local-moments-v1",
            scientificPromotion: false,
            radiativePhotosphere: true,
            temperatureIsTeff: true,
            temperatureUnits: nil,
            frames: stack.frames
        )
        let wrongMapping = MRIAtlasPlaybackDescriptor(
            manifest: stack.manifest,
            firstFrame: stack.firstFrame,
            sourceClass: "external-shearing-box",
            mappingContract: "unvalidated-global-morphology",
            scientificPromotion: false,
            radiativePhotosphere: true,
            temperatureIsTeff: true,
            temperatureUnits: "K",
            frames: stack.frames
        )
        let truthTablePassed = radiative.rendersTemporalRadiance
            && !mixedA.rendersTemporalRadiance
            && !mixedB.rendersTemporalRadiance
            && !bootstrapClaimingRadiative.rendersTemporalRadiance
            && !missingUnits.rendersTemporalRadiance
            && !wrongMapping.rendersTemporalRadiance
            && stack.isAxisymmetricLocalMomentsDiagnostic
        let previewDerivedDataPriorityPassed =
            ProjectPaths.previewRendererDerivedDataPath(environment: [
                "BH_PREVIEW_DERIVED_DATA_PATH": "/private/tmp/preview-explicit",
                "BH_DERIVED_DATA_PATH": "/private/tmp/shared",
            ]) == "/private/tmp/preview-explicit"
            && ProjectPaths.previewRendererDerivedDataPath(environment: [
                "BH_PREVIEW_DERIVED_DATA_PATH": " \n ",
                "BH_DERIVED_DATA_PATH": "/private/tmp/shared",
            ]) == "/private/tmp/shared"
            && ProjectPaths.previewRendererDerivedDataPath(environment: [:])
                == "/tmp/BlackholeDD_preview_fast"

        var finiteUpdates = 0
        for tick in 0...30 {
            if let sample = stack.sample(at: Double(tick) / 30.0),
               sample.orbit.isFinite, sample.activity.isFinite {
                finiteUpdates += 1
            }
        }
        let payload: [String: Any] = [
            "passed": interpolationPassed && truthTablePassed
                && previewDerivedDataPriorityPassed && finiteUpdates >= 21
                && artifactAdmission.manifest != nil
                && ProjectPaths.physicsArtifactCacheRoot.path.hasSuffix(
                    "/Library/Caches/Blackhole/physics-artifacts-v1"
                ),
            "mode": "diagnosticStaticRadiance",
            "frameCount": stack.frames.count,
            "finiteDiagnosticUpdatesPerSecondAt30Hz": finiteUpdates,
            "interpolationPassed": interpolationPassed,
            "radiativeTruthTablePassed": truthTablePassed,
            "previewDerivedDataPriorityPassed":
                previewDerivedDataPriorityPassed,
            "midOrbit": mid.orbit,
            "midActivity": mid.activity,
            "activityLevels": stack.frames.map(\.activity),
            "artifactFingerprint": artifactAdmission.token,
            "artifactDependencyCount": artifactAdmission.dependentArtifacts.count,
            "defaultPhysicsArtifactCacheRoot": ProjectPaths.physicsArtifactCacheRoot.path,
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
        if payload["passed"] as? Bool != true { exit(1) }
    }
}
''',
        encoding="utf-8",
    )
    executable = OUT / "mri_playback_harness"
    compile_result = subprocess.run(
        [
            *swift_prefix,
            str(ROOT / "tools/GargantuaLauncher/LauncherModels.swift"),
            str(harness),
            "-o", str(executable),
        ],
        cwd=ROOT,
        env=swift_env,
        text=True,
        capture_output=True,
    )
    runtime: dict[str, object] = {}
    runtime_stderr = ""
    if compile_result.returncode == 0:
        baseline_fixture = active_bootstrap_fixture("active_bootstrap")
        run_result = subprocess.run(
            [str(executable)],
            cwd=baseline_fixture,
            env={**os.environ, "BH_PROJECT_ROOT": str(baseline_fixture)},
            text=True,
            capture_output=True,
            timeout=30,
        )
        runtime_stderr = run_result.stderr[-2000:]
        try:
            runtime = json.loads(run_result.stdout)
        except json.JSONDecodeError:
            runtime = {}
        checks["swiftDescriptorHarnessPassed"] = (
            run_result.returncode == 0 and runtime.get("passed") is True
        )

        def fixture_root_for(name: str) -> Path:
            fixture_root = OUT / name
            shutil.copytree(
                baseline_fixture,
                fixture_root,
            )
            return fixture_root

        def fixture_rejected(fixture_root: Path) -> bool:
            result = subprocess.run(
                [str(executable)],
                cwd=fixture_root,
                env={**os.environ, "BH_PROJECT_ROOT": str(fixture_root)},
                text=True,
                capture_output=True,
                timeout=30,
            )
            return result.returncode != 0

        def admitted_artifact_mutation_rejected(
            name: str,
            mutation: str,
        ) -> bool:
            fixture_root = fixture_root_for(name)
            manifest_path = fixture_root / "data/mri/atlas_stack/manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            source_paths: set[Path] = set()
            for entry in manifest["frames"]:
                sidecar = json.loads(
                    (manifest_path.parent / entry["sidecarPath"]).read_text(
                        encoding="utf-8"
                    )
                )
                source_paths.add(Path(sidecar["source"]))
            source_hashes_before = {
                str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in source_paths
            }
            result = subprocess.run(
                [str(executable)],
                cwd=fixture_root,
                env={
                    **os.environ,
                    "BH_PROJECT_ROOT": str(fixture_root),
                    "MRI_ARTIFACT_ADMISSION_MUTATION": mutation,
                },
                text=True,
                capture_output=True,
                timeout=30,
            )
            source_hashes_after = {
                str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in source_paths
            }
            try:
                payload = json.loads(result.stdout)
            except json.JSONDecodeError:
                payload = {}
            return (
                result.returncode == 0
                and payload.get("passed") is True
                and payload.get("mutation") == mutation
                and source_hashes_before == source_hashes_after
            )

        checks["sameSourceManifestReplacementInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "same_source_manifest_replacement",
                "same-source-manifest-replacement",
            )
        )
        checks["sameSourceAtlasReplacementInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "same_source_atlas_replacement",
                "same-source-atlas-replacement",
            )
        )
        checks["dependentSidecarReplacementInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "dependent_sidecar_replacement",
                "dependent-sidecar-replacement",
            )
        )
        checks["activeAtlasBuilderEditInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "active_atlas_builder_edit",
                "atlas-builder-edit",
            )
        )
        checks["activeStackBuilderEditInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "active_stack_builder_edit",
                "stack-builder-edit",
            )
        )
        checks["activeIdentityValidatorEditInvalidatesAdmission"] = (
            admitted_artifact_mutation_rejected(
                "active_identity_validator_edit",
                "identity-validator-edit",
            )
        )

        def later_spatial_temperature_rejected(name: str, replacement: float) -> bool:
            fixture_root = fixture_root_for(name)
            manifest_path = fixture_root / "data/mri/atlas_stack/manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            # Keep frame zero pristine and forge a later frame. Rebind every
            # declared hash so rejection proves the complete payload scan rather
            # than first-frame-only or SHA-only validation.
            entry = manifest["frames"][1]
            atlas_path = manifest_path.parent / entry["path"]
            sidecar_path = manifest_path.parent / entry["sidecarPath"]
            payload = bytearray(atlas_path.read_bytes())
            struct.pack_into("<f", payload, 16, replacement)
            atlas_path.write_bytes(payload)
            atlas_sha = hashlib.sha256(payload).hexdigest()
            sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
            sidecar["atlasSHA256"] = atlas_sha
            sidecar_path.write_text(
                json.dumps(sidecar, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            entry["atlasSHA256"] = atlas_sha
            entry["metadataSHA256"] = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
            manifest_path.write_text(
                json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            return fixture_rejected(fixture_root)

        checks["firstGoodLaterSpatialPatternNegativeControlRejected"] = (
            later_spatial_temperature_rejected("later_spatial_temperature", 1.125)
        )

        builder_fixture = fixture_root_for("builder_mismatch")
        builder_manifest_path = builder_fixture / "data/mri/atlas_stack/manifest.json"
        builder_manifest = json.loads(builder_manifest_path.read_text(encoding="utf-8"))
        builder_manifest["builder"]["scriptSHA256"] = "0" * 64
        builder_manifest_path.write_text(
            json.dumps(builder_manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        checks["actualStackBuilderMismatchRejected"] = fixture_rejected(builder_fixture)

        hash_fixture = fixture_root_for("later_frame_hash_mismatch")
        hash_manifest_path = hash_fixture / "data/mri/atlas_stack/manifest.json"
        hash_manifest = json.loads(hash_manifest_path.read_text(encoding="utf-8"))
        later_entry = hash_manifest["frames"][1]
        later_atlas = hash_manifest_path.parent / later_entry["path"]
        later_payload = bytearray(later_atlas.read_bytes())
        later_payload[0] ^= 0x01
        later_atlas.write_bytes(later_payload)
        checks["laterFrameHashMismatchRejected"] = fixture_rejected(hash_fixture)
    else:
        checks["swiftDescriptorHarnessPassed"] = False
        checks["sameSourceManifestReplacementInvalidatesAdmission"] = False
        checks["sameSourceAtlasReplacementInvalidatesAdmission"] = False
        checks["dependentSidecarReplacementInvalidatesAdmission"] = False
        checks["activeAtlasBuilderEditInvalidatesAdmission"] = False
        checks["activeStackBuilderEditInvalidatesAdmission"] = False
        checks["activeIdentityValidatorEditInvalidatesAdmission"] = False
        checks["firstGoodLaterSpatialPatternNegativeControlRejected"] = False
        checks["actualStackBuilderMismatchRejected"] = False
        checks["laterFrameHashMismatchRejected"] = False

    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "passed": not failures,
        "status": "PASS" if not failures else "FAIL",
        "checks": checks,
        "failures": failures,
        "runtime": runtime,
        "previewProtocolRuntime": protocol_runtime,
        "previewProtocolCompileStderr": protocol_compile_result.stderr[-3000:],
        "previewProtocolRuntimeStderr": protocol_runtime_stderr,
        "compileStderr": compile_result.stderr[-3000:],
        "runtimeStderr": runtime_stderr,
        "claims": {
            "bootstrap": "only measured diagnostic statistics vary; image morphology and analytic NT T_eff remain fixed",
            "radiative": "time rendering requires certified external HDF5, axisymmetric-local-moments-v1, radiative photosphere, T_eff, and declared temperature units",
            "globalMorphology": "not provided or synthesized",
        },
    }
    report_path = OUT / "validation.json"
    report_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={report_path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
