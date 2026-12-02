#!/usr/bin/env python3
"""Adversarially validate the GUI MRI renderer-admission boundary.

The launcher may inspect raw HDF5 while preparing a scientifically identified
atlas, but an admitted renderer command must receive only that atlas. This
small standalone Swift harness compiles the production planner and proves that
missing/stale/forged bindings fail closed without emitting ``--disk-hdf5``.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "tools/GargantuaLauncher/LauncherModels.swift"
PLANNER = ROOT / "tools/GargantuaLauncher/RenderCommandPlanner.swift"
REPORT = Path("/private/tmp/bh_mri_planner_admission.json")

HARNESS = r'''import Foundation

@main
struct MRIPlannerAdmissionHarness {
    static func inputs(
        source: SourceModelOption,
        diskPath: String,
        binding: MRICommandSourceBinding?
    ) -> RenderCommandInputs {
        var value = RenderCommandInputs(
            source: source,
            blackHoleMetric: .kerr,
            spin: 0.6,
            observerMode: .camera,
            renderIntentID: "rendered",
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
            diskHDF5Path: diskPath,
            outputPath: "/private/tmp/bh_mri_planner_admission.png",
            taaSamples: 1
        )
        value.mriSourceBinding = binding
        return value
    }

    static func row(
        _ name: String,
        source: SourceModelOption,
        diskPath: String,
        binding: MRICommandSourceBinding?
    ) -> [String: Any] {
        let plan = RenderCommandPlanner.plan(
            for: inputs(source: source, diskPath: diskPath, binding: binding)
        )
        return [
            "name": name,
            "arguments": plan.arguments,
            "admissionError": plan.admissionError.map { $0 as Any } ?? NSNull(),
        ]
    }

    static func main() throws {
        let manifest = LauncherOptionsManifest.load()
        guard let source = manifest.sourceModels.first(where: {
            $0.id == "mri-shearing-box-disk-v1"
        }) else {
            throw NSError(
                domain: "MRIPlannerAdmissionHarness",
                code: 1,
                userInfo: [NSLocalizedDescriptionKey: "MRI source missing"]
            )
        }
        let root = ProjectPaths.repositoryRoot
        let bundled = root
            .appendingPathComponent("data/mri/shearing_box_snapshot.h5").path
        guard let external = ProcessInfo.processInfo.environment["MRI_EXTERNAL_FAKE"],
              let externalAtlas = ProcessInfo.processInfo.environment["MRI_EXTERNAL_ATLAS"],
              let bootstrapAtlas = ProcessInfo.processInfo.environment["MRI_BOOTSTRAP_ATLAS"],
              let bootstrapManifest = ProcessInfo.processInfo.environment["MRI_BOOTSTRAP_MANIFEST"]
        else {
            throw NSError(
                domain: "MRIPlannerAdmissionHarness",
                code: 2,
                userInfo: [NSLocalizedDescriptionKey: "fixture environment missing"]
            )
        }
        let shaA = String(repeating: "a", count: 64)
        let shaB = String(repeating: "b", count: 64)
        let shaC = String(repeating: "c", count: 64)
        let bootstrap = MRICommandSourceBinding(
            selectedSourcePath: bundled,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: nil,
            atlasFirstFrame: bootstrapAtlas,
            atlasManifest: bootstrapManifest,
            trustedBootstrap: true,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let externalSingle = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: shaB,
            atlasFirstFrame: externalAtlas,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let externalTemporal = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: shaB,
            atlasFirstFrame: externalAtlas,
            atlasManifest: bootstrapManifest,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let missingAtlas = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: shaB,
            atlasFirstFrame: nil,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let bootstrapMissingManifest = MRICommandSourceBinding(
            selectedSourcePath: bundled,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: nil,
            atlasFirstFrame: bootstrapAtlas,
            atlasManifest: nil,
            trustedBootstrap: true,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let staleSHA = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaC,
            runIdentitySHA256: shaB,
            atlasFirstFrame: externalAtlas,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let wrongPath = MRICommandSourceBinding(
            selectedSourcePath: bundled,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: shaB,
            atlasFirstFrame: externalAtlas,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let missingRunIdentity = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: nil,
            atlasFirstFrame: externalAtlas,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let externalAsBootstrap = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: nil,
            atlasFirstFrame: externalAtlas,
            atlasManifest: bootstrapManifest,
            trustedBootstrap: true,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaC
        )
        let staleArtifact = MRICommandSourceBinding(
            selectedSourcePath: external,
            validatedSourceSHA256: shaA,
            currentSourceSHA256: shaA,
            runIdentitySHA256: shaB,
            atlasFirstFrame: externalAtlas,
            atlasManifest: nil,
            trustedBootstrap: false,
            validatedArtifactFingerprint: shaC,
            currentArtifactFingerprint: shaB
        )
        let rows: [[String: Any]] = [
            row(
                "valid_bootstrap_stack",
                source: source,
                diskPath: bundled,
                binding: bootstrap
            ),
            row(
                "valid_external_single_atlas",
                source: source,
                diskPath: external,
                binding: externalSingle
            ),
            row(
                "valid_external_temporal_atlas",
                source: source,
                diskPath: external,
                binding: externalTemporal
            ),
            row(
                "missing_atlas",
                source: source,
                diskPath: external,
                binding: missingAtlas
            ),
            row(
                "bootstrap_missing_manifest",
                source: source,
                diskPath: bundled,
                binding: bootstrapMissingManifest
            ),
            row(
                "stale_source_sha",
                source: source,
                diskPath: external,
                binding: staleSHA
            ),
            row(
                "stale_artifact_fingerprint",
                source: source,
                diskPath: external,
                binding: staleArtifact
            ),
            row(
                "selected_path_mismatch",
                source: source,
                diskPath: external,
                binding: wrongPath
            ),
            row(
                "external_missing_run_identity",
                source: source,
                diskPath: external,
                binding: missingRunIdentity
            ),
            row(
                "external_claims_bootstrap",
                source: source,
                diskPath: external,
                binding: externalAsBootstrap
            ),
            row(
                "missing_binding",
                source: source,
                diskPath: external,
                binding: nil
            ),
        ]
        let payload: [String: Any] = ["rows": rows]
        let data = try JSONSerialization.data(
            withJSONObject: payload,
            options: [.prettyPrinted, .sortedKeys]
        )
        FileHandle.standardOutput.write(data)
        FileHandle.standardOutput.write(Data("\n".utf8))
    }
}
'''


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def flag_count(arguments: list[str], flag: str) -> int:
    return sum(value == flag for value in arguments)


def main() -> None:
    failures: list[str] = []
    with tempfile.TemporaryDirectory(
        prefix="bh_mri_planner_admission_",
        dir="/private/tmp",
    ) as temporary:
        temp = Path(temporary)
        harness = temp / "MRIPlannerAdmissionHarness.swift"
        binary = temp / "MRIPlannerAdmissionHarness"
        external = temp / "external_snapshot.h5"
        external_atlas = temp / "external_atlas.bin"
        bootstrap_atlas = temp / "bootstrap_atlas.bin"
        bootstrap_manifest = temp / "manifest.json"
        harness.write_text(HARNESS, encoding="utf-8")
        external.write_bytes(b"planner fixture: raw HDF5 path only; never opened\n")
        external_atlas.write_bytes(b"planner fixture atlas\n")
        bootstrap_atlas.write_bytes(b"planner fixture bootstrap atlas\n")
        bootstrap_manifest.write_text('{"schema":"planner-fixture"}\n', encoding="utf-8")

        prefix, compile_environment = swift_compile_prefix()
        compile_command = [
            *prefix,
            "-parse-as-library",
            str(MODELS),
            str(PLANNER),
            str(harness),
            "-o",
            str(binary),
        ]
        compiled = subprocess.run(
            compile_command,
            cwd=ROOT,
            env=compile_environment,
            text=True,
            capture_output=True,
            timeout=120,
        )
        if compiled.returncode != 0:
            failures.append("production MRI planner harness failed to compile")
            rows: list[dict[str, Any]] = []
            run_returncode: int | None = None
            run_stderr = ""
        else:
            environment = compile_environment.copy()
            environment.update(
                {
                    "BH_PROJECT_ROOT": str(ROOT),
                    "MRI_EXTERNAL_FAKE": str(external),
                    "MRI_EXTERNAL_ATLAS": str(external_atlas),
                    "MRI_BOOTSTRAP_ATLAS": str(bootstrap_atlas),
                    "MRI_BOOTSTRAP_MANIFEST": str(bootstrap_manifest),
                }
            )
            completed = subprocess.run(
                [str(binary)],
                cwd=ROOT,
                env=environment,
                text=True,
                capture_output=True,
                timeout=30,
            )
            run_returncode = completed.returncode
            run_stderr = completed.stderr
            if completed.returncode != 0:
                failures.append("production MRI planner harness failed at runtime")
                rows = []
            else:
                try:
                    rows = json.loads(completed.stdout)["rows"]
                except (json.JSONDecodeError, KeyError, TypeError):
                    failures.append("production MRI planner harness emitted invalid JSON")
                    rows = []

        accepted = {
            "valid_bootstrap_stack": {"stack": True},
            "valid_external_single_atlas": {"stack": False},
            "valid_external_temporal_atlas": {"stack": True},
        }
        rejected = {
            "missing_atlas",
            "bootstrap_missing_manifest",
            "stale_source_sha",
            "stale_artifact_fingerprint",
            "selected_path_mismatch",
            "external_missing_run_identity",
            "external_claims_bootstrap",
            "missing_binding",
        }
        by_name = {str(row.get("name")): row for row in rows}
        if set(by_name) != set(accepted) | rejected:
            failures.append(
                "planner harness case set mismatch: "
                f"{sorted(by_name)}"
            )
        for name, expectation in accepted.items():
            row = by_name.get(name, {})
            arguments = [str(value) for value in row.get("arguments", [])]
            if row.get("admissionError") is not None:
                failures.append(f"{name}: valid binding was rejected")
            if flag_count(arguments, "--disk-atlas") != 1:
                failures.append(f"{name}: admitted binding lacks exactly one --disk-atlas")
            expected_stack_count = 1 if expectation["stack"] else 0
            if flag_count(arguments, "--disk-atlas-stack") != expected_stack_count:
                failures.append(
                    f"{name}: unexpected --disk-atlas-stack count "
                    f"{flag_count(arguments, '--disk-atlas-stack')}"
                )
            if "--disk-hdf5" in arguments:
                failures.append(f"{name}: raw --disk-hdf5 escaped into renderer argv")
        for name in sorted(rejected):
            row = by_name.get(name, {})
            arguments = [str(value) for value in row.get("arguments", [])]
            if row.get("admissionError") is None:
                failures.append(f"{name}: invalid binding was admitted")
            if arguments:
                failures.append(f"{name}: rejected plan retained renderer arguments")
            if "--disk-hdf5" in arguments:
                failures.append(f"{name}: rejected plan fell back to raw --disk-hdf5")

        report: dict[str, Any] = {
            "passed": not failures,
            "scientificPromotion": False,
            "scope": (
                "GargantuaLauncher MRI command admission only; atlas/HDF5 "
                "scientific content is validated by separate contracts"
            ),
            "acceptedCases": sorted(accepted),
            "rejectedCases": sorted(rejected),
            "failures": failures,
            "rows": rows,
            "compile": {
                "command": compile_command,
                "returnCode": compiled.returncode,
                "stderrTail": compiled.stderr[-4000:],
            },
            "run": {
                "returnCode": run_returncode,
                "stderrTail": run_stderr[-4000:],
            },
            "artifacts": {
                str(MODELS): sha256(MODELS),
                str(PLANNER): sha256(PLANNER),
                str(Path(__file__)): sha256(Path(__file__)),
            },
        }
        report_temp = REPORT.with_name(f".{REPORT.name}.{os.getpid()}.tmp")
        report_temp.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        report_temp.replace(REPORT)
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "rows"},
            indent=2,
            sort_keys=True,
        )
    )
    print(f"report={REPORT}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
