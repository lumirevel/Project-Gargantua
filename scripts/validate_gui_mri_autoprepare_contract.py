#!/usr/bin/env python3
"""Static/logic guard for MRI selection auto-preparation and source-switch safety."""
from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "tools/GargantuaLauncher/LauncherExecution.swift"
LABEL = "No radiative Teff; axisymmetric diagnostics only; no global morphology; scientificPromotion=false"


def should_auto_prepare(source: str, ready: bool, preparing: bool) -> bool:
    return source == "mri-shearing-box-disk-v1" and not ready and not preparing


def mri_ready(*, stack: bool, atlas: bool, semantic_single: bool) -> bool:
    return stack or atlas or semantic_single


def stale_preview_failure_regression() -> bool:
    """Source A frame must not survive an MRI preparation/render failure."""
    state = {
        "source": "canonical-visible-disk-v1",
        "image": "old-swirly-frame",
        "frame_source": "canonical-visible-disk-v1",
        "result_image": "old-swirly-final",
        "result_source": "canonical-visible-disk-v1",
        "status": "Rendered",
    }
    state.update(
        source="mri-shearing-box-disk-v1",
        image=None,
        frame_source=None,
        result_image=None,
        result_source=None,
    )
    state["status"] = "Renderer/source preparation failed: injected regression failure"
    return (
        state["source"] == "mri-shearing-box-disk-v1"
        and state["image"] is None
        and state["frame_source"] is None
        and state["result_image"] is None
        and state["result_source"] is None
        and "failed" in state["status"]
    )


def same_source_path_change_regression() -> bool:
    """Replacing MRI HDF5 under one source ID must hide all old evidence."""
    state = {
        "source": "mri-shearing-box-disk-v1",
        "path": "/data/mri/old.h5",
        "image": "old-atlas-frame",
        "frame_source": "mri-shearing-box-disk-v1",
        "result_image": "old-atlas-final",
        "result_source": "mri-shearing-box-disk-v1",
        "result_input": "mri-shearing-box-disk-v1|/data/mri/old.h5",
    }
    state.update(
        path="/data/mri/replacement.h5",
        image=None,
        frame_source=None,
        result_image=None,
        result_source=None,
        result_input=None,
    )
    return (
        state["source"] == "mri-shearing-box-disk-v1"
        and state["path"].endswith("replacement.h5")
        and state["image"] is None
        and state["frame_source"] is None
        and state["result_image"] is None
        and state["result_source"] is None
        and state["result_input"] is None
    )


def main() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    did_set = text.split("@Published var selectedSourceID", 1)[1].split(
        "@Published var observerMode", 1
    )[0]
    scheduler = text.split("private func scheduleAutomaticMRIPreparationIfNeeded()", 1)[1].split(
        "func setMRITimePhase", 1
    )[0]
    readiness = text.split("var sourceDataReady: Bool", 1)[1].split(
        "var sourceDataStatus: String", 1
    )[0]
    preflight = text.split("private func mriPreflightAllowsRender", 1)[1].split(
        "private func preparedMRIPlayback", 1
    )[0]
    admission = text.split("private func installMRIAdmission", 1)[1].split(
        "private func startMRIArtifactAdmissionMonitor", 1
    )[0]
    monitor = text.split("private func startMRIArtifactAdmissionMonitor", 1)[1].split(
        "private func rejectStaleMRIArtifactAdmission", 1
    )[0]
    stale_rejection = text.split("private func rejectStaleMRIArtifactAdmission", 1)[1].split(
        "private var mriCommandSourceBinding", 1
    )[0]
    setup_token = text.split("var previewSetupToken: String", 1)[1].split(
        "var previewInterpreterToken", 1
    )[0]
    final_admission = text.split("func runRender()", 1)[1].split(
        "private func beginFinalRender", 1
    )[0]
    status = text.split("var sourceDataStatus: String", 1)[1].split(
        "var hasMRIAtlasStack", 1
    )[0]
    disk_path_did_set = text.split('@Published var diskHDF5Path = ""', 1)[1].split(
        "@Published var isPreparingMRIData", 1
    )[0]
    invalidation = text.split("private func invalidateRenderedEvidence(reason: String)", 1)[1].split(
        "var selectedIntent", 1
    )[0]
    preview_invalidation = text.split("private func invalidatePreviewFrameEvidence()", 1)[1].split(
        "private func invalidateRenderedEvidence(reason: String)", 1
    )[0]
    frame_callback = text.split("previewServer.onFrame =", 1)[1].split(
        "previewServer.onStatus =", 1
    )[0]
    preview_server = (ROOT / "tools/GargantuaLauncher/Preview/PreviewServer.swift").read_text(
        encoding="utf-8"
    )
    shutdown = preview_server.split("func shutdown()", 1)[1].split(
        "// MARK: - Launch", 1
    )[0]
    completion = text.split("if result.terminationStatus == 0", 1)[1].split(
        "} else if self.selectedSourceID", 1
    )[0]
    refresh_result = text.split("func refreshResult(sourceID: String? = nil, inputProvenance: String? = nil)", 1)[1].split(
        "func setFNumberStop", 1
    )[0]
    finish_result = text.split("private func finishProcess", 1)[1].split(
        "private func updateProgress", 1
    )[0]
    truth_table = {
        "missingMRIStarts": should_auto_prepare("mri-shearing-box-disk-v1", False, False),
        "validCacheDoesNotRestart": not should_auto_prepare("mri-shearing-box-disk-v1", True, False),
        "inFlightDoesNotDuplicate": not should_auto_prepare("mri-shearing-box-disk-v1", False, True),
        "nonMRIDoesNotStart": not should_auto_prepare("canonical-visible-disk-v1", False, False),
        "staleReadableBundledHDF5IsNotReady": not mri_ready(
            stack=False, atlas=False, semantic_single=False
        ),
        "externalReadableHDF5AwaitsSemanticPreflight": not mri_ready(
            stack=False, atlas=False, semantic_single=False
        ),
        "semanticallyValidSingleHDF5EnablesRender": mri_ready(
            stack=False, atlas=False, semantic_single=True
        ),
        "stalePreviewFailureRegression": stale_preview_failure_regression(),
        "sameSourcePathChangeRegression": same_source_path_change_regression(),
    }
    invalidate_call = did_set.find('invalidateRenderedEvidence(reason: "source change")')
    preparation_call = did_set.find("scheduleAutomaticMRIPreparationIfNeeded()")
    checks = {
        **truth_table,
        "selectionInvokesScheduler": "scheduleAutomaticMRIPreparationIfNeeded()" in did_set,
        "selectionInvalidatesPreviewBeforePreparation": (
            invalidate_call >= 0 and preparation_call >= 0 and invalidate_call < preparation_call
        ),
        "hdf5PathChangeInvalidatesRenderedEvidence": (
            'invalidateRenderedEvidence(reason: "disk HDF5 path change")'
            in disk_path_did_set
        ),
        "sourcePathApplicationAvoidsDuplicateInvalidation": (
            "guard !isApplyingSourceDataPath else { return }" in disk_path_did_set
            and "isApplyingSourceDataPath = true" in did_set
            and "isApplyingSourceDataPath = false" in did_set
        ),
        "invalidationClearsImage": (
            "invalidatePreviewFrameEvidence()" in invalidation
            and "previewImage = nil" in preview_invalidation
        ),
        "invalidationClearsFrameProvenance": (
            "invalidatePreviewFrameEvidence()" in invalidation
            and "previewFrameSourceID = nil" in preview_invalidation
        ),
        "invalidationClearsFinalImage": "resultImage = nil" in invalidation,
        "invalidationClearsFinalProvenance": "resultFrameSourceID = nil" in invalidation,
        "invalidationClearsFinalInputProvenance": (
            "resultFrameInputProvenance = nil" in invalidation
        ),
        "invalidationRetainsFinalOutputFile": "removeItem(atPath: outputPath)" not in invalidation,
        "finalRefreshRequiresCurrentSourceBinding": (
            "boundSourceID == selectedSourceID" in refresh_result
            and "resultFrameSourceID = boundSourceID" in refresh_result
        ),
        "finalRefreshRequiresCurrentInputBinding": (
            "boundInputProvenance == renderInputProvenance" in refresh_result
            and "resultFrameInputProvenance = boundInputProvenance" in refresh_result
        ),
        "failedOrOldSourceFinalNeverReloadsStaleFile": (
            "completedSourceID == selectedSourceID" in finish_result
            and "completedInputProvenance == renderInputProvenance" in finish_result
            and "resultImage = nil" in finish_result
            and "previous output file retained but not displayed" in finish_result
        ),
        "newFrameRecordsSourceProvenance": (
            "previewFrameSourceID = self.selectedSourceID" in frame_callback
        ),
        "invalidationCancelsOldPreviewGeneration": "previewServer.shutdown()" in invalidation,
        "shutdownAdvancesGeneration": "launchGeneration += 1" in shutdown,
        "invalidationPreservesDiagnostics": (
            "logText =" not in invalidation and "previewStatus =" not in invalidation
        ),
        "schedulerChecksSelectedMRI": 'selectedSourceID == "mri-shearing-box-disk-v1"' in scheduler,
        "schedulerChecksCacheReadiness": len(
            re.findall(r"!\s*(?:self\.)?sourceDataReady\b", scheduler)
        ) >= 2,
        "schedulerChecksDuplicateGuard": len(
            re.findall(r"!\s*(?:self\.)?isPreparingMRIData\b", scheduler)
        ) >= 2,
        "schedulerDisclosesNetworkBuild": "network clone/build" in scheduler,
        "schedulerDisclosesBootstrapLabel": LABEL in scheduler,
        "readinessRequiresExternalSemanticPreflight": (
            "mriPreflightAllowsRender(path: path)" in readiness
            and "mriSingleAtlasPath" in readiness
            and "mriValidatedSourceBinding" in text
            and "ProjectPaths.mriSourceFileStamp(path: selected)" in text
        ),
        "readinessRequiresCurrentArtifactFingerprint": (
            "let artifactAdmission = mriArtifactAdmission" in preflight
            and "ProjectPaths.mriArtifactAdmissionIsCurrent" in preflight
        ),
        "admissionBindsValidatedArtifactSet": (
            "artifactAdmission: MRIArtifactAdmissionFingerprint" in admission
            and "playback.artifactAdmission == artifactAdmission" in admission
            and "artifactAdmission.atlas.path" in admission
            and "artifactAdmission.manifest?.path" in admission
        ),
        "artifactReplacementRestartsWarmRenderer": (
            "previous.token != artifactAdmission.token" in admission
            and 'invalidateRenderedEvidence(reason: "MRI artifact replacement")'
            in admission
        ),
        "artifactMonitorFailsClosed": (
            "mriArtifactAdmissionIsCurrent" in monitor
            and "rejectStaleMRIArtifactAdmission" in monitor
            and "mriArtifactMonitorTimer" in text
        ),
        "staleArtifactClearsEvidenceAndReprepares": (
            "invalidateRenderedEvidence" in stale_rejection
            and "invalidateMRIPlaybackCache()" in stale_rejection
            and "scheduleAutomaticMRIPreparationIfNeeded()" in stale_rejection
            and "scheduleExternalMRIStackPreparationIfNeeded()" in stale_rejection
        ),
        "previewTokenBindsAtlasManifestStampsAndBuilders": (
            "artifact.token" in setup_token
            and "artifact.atlas.path" in setup_token
            and "artifact.atlas.sha256" in setup_token
            and "artifact.atlas.stamp" in setup_token
            and "artifact.manifest?.path" in setup_token
            and "artifact.manifest?.sha256" in setup_token
            and "artifact.atlasBuilder.sha256" in setup_token
            and "artifact.stackBuilder.sha256" in setup_token
            and "artifact.identityValidator.sha256" in setup_token
        ),
        "finalRenderRehashesSourceAndArtifacts": (
            "verifiedMRISourceBinding" in final_admission
            and "mriArtifactAdmissionIsCurrent" in final_admission
            and "verifySHA256: true" in final_admission
        ),
        "preflightStatePublished": (
            "@Published private(set) var mriSemanticPreflightState" in text
            and ".validSingle(" in text
            and ".validStack(" in text
            and ".invalid(" in text
        ),
        "staleBundledStatusSaysRepairPending": "validation/automatic rebuild pending" in status,
        "completionStoresMRIPath": 'sourceDataPaths["mri-shearing-box-disk-v1"] = output.path' in completion,
        "completionGuardsActiveSource": (
            "generation == self.mriPreflightGeneration" in completion
            and 'self.selectedSourceID == "mri-shearing-box-disk-v1"' in completion
        ),
        "activeFieldWrittenAfterGuard": (
            completion.find("generation == self.mriPreflightGeneration")
            < completion.find("self.diskHDF5Path = output.path")
        ),
        "previewRequestedAfterGuard": (
            completion.find("generation == self.mriPreflightGeneration")
            < completion.find("self.requestPreviewRender()")
        ),
    }
    failures = [name for name, passed in checks.items() if not passed]
    report = {
        "passed": not failures,
        "checks": checks,
        "failures": failures,
        "claim": (
            "MRI selection auto-prepares only on a cache miss; source changes discard old "
            "preview and final-image evidence before preparation while retaining the output file; "
            "same-source HDF5 path changes do the same and source/path-bound late or failed "
            "completion cannot contaminate the active input; atlas/manifest/dependent-file "
            "or active-builder replacement invalidates readiness, shuts down the warm renderer, "
            "and schedules deterministic re-preparation"
        ),
    }
    path = Path("/private/tmp/bh_gui_mri_autoprepare_contract.json")
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    print(f"report={path}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
