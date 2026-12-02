#!/usr/bin/env python3
"""Validate fail-closed custody for incomplete paper-grade render outputs.

This test executes the production Swift quarantine helper in an isolated
current-account directory. It does not run Metal and it never promotes a
scientific result.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
QUARANTINE_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "ScientificOutputQuarantine.swift"
)
OUTPUTS_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderOutputs.swift"
)
APP_MAIN_SWIFT = ROOT / "Blackhole" / "Sources" / "App" / "AppMain.swift"
SOURCE_LIST = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def run(
    command: list[str],
    *,
    env: dict[str, str],
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )


def source_contract_errors(
    quarantine_source: str,
    outputs_source: str,
    app_source: str,
    source_list: str,
) -> list[str]:
    errors: list[str] = []
    required_quarantine = (
        'static let namespaceMarker = ".incomplete-scoped."',
        "O_NOFOLLOW",
        "O_EXCL",
        "UInt32(RENAME_EXCL)",
        "QUARANTINED-HASHED",
        "PRIMARY_QUARANTINE_MOVE_FAILED",
        "QUARANTINED_TO_RECOVERY_NAME",
        "ORDINARY_PATH_REMAINS",
        "quarantinePaperGradeOutputsAfterFailure",
        "writeResultSidecarExclusive",
        "paper-grade output would overwrite an existing path",
        'requestedPath: collisionPath + ".json"',
        'requestedPath: imagePath + ".physics.json"',
        "digest.sha256 == expectedSHA256",
        "before.st_nlink == 1",
        "after.st_nlink == 1",
        "movedStat.st_nlink == 1",
        "reopenedStat.st_dev == parent.device",
        "reopenedStat.st_ino == parent.inode",
        "PARENT_PATH_IDENTITY_CHANGED",
        "SOURCE_LINK_COUNT_NOT_ONE",
        "writeRenderFailureCustodyManifestExclusive",
        '"RENDER-FAILED-QUARANTINED"',
    )
    for token in required_quarantine:
        if token not in quarantine_source:
            errors.append(f"quarantine helper missing {token!r}")
    required_outputs = (
        "guard meta.scienceCertificationRequested else { return }",
        "ScientificOutputQuarantine.quarantine(",
        "ScientificOutputQuarantine.writeResultSidecarExclusive(",
        'status: "INCOMPLETE-SCOPED-CLOSED"',
        "fullRendererPromotion: false",
        "wholeRendererPromotionAllowed: false",
        "exposureDiagnostics: exposureDiagnostics",
    )
    for token in required_outputs:
        if token not in outputs_source:
            errors.append(f"result producer missing {token!r}")
    guard_index = outputs_source.find(
        "guard meta.scienceCertificationRequested else { return }"
    )
    quarantine_index = outputs_source.find(
        "ScientificOutputQuarantine.quarantine("
    )
    if guard_index < 0 or quarantine_index < 0 or guard_index > quarantine_index:
        errors.append(
            "paper-grade-only guard does not dominate output quarantine"
        )
    forbidden_outputs = (
        'status: "COMPLETED"',
        'imageOutPath + ".science-result.json"',
        "try resultData.write(to:",
    )
    for token in forbidden_outputs:
        if token in outputs_source:
            errors.append(f"result producer contains forbidden {token!r}")
    if (
        "try ScientificOutputQuarantine.validateFreshPaperGradeOutputs("
        not in app_source
    ):
        errors.append("AppMain omits pre-render fresh-output validation")
    if (
        ".quarantinePaperGradeOutputsAfterFailure("
        not in app_source
        or "static func quarantinePaperGradeOutputsAfterFailure("
        not in quarantine_source
    ):
        errors.append(
            "paper-grade render-error path omits partial-output custody"
        )
    if ".quarantinePaperGradeOutputsAfterFailure(" not in app_source:
        errors.append("AppMain omits render-error output quarantine")
    if ".writeRenderFailureCustodyManifestExclusive(" not in app_source:
        errors.append("AppMain omits failed-render custody manifest")
    paper_branch_index = app_source.find(
        "if scientificAdmissionRequest.isPaperGrade {"
    )
    preflight_index = app_source.find(
        "try ScientificOutputQuarantine.validateFreshPaperGradeOutputs("
    )
    if (
        paper_branch_index < 0
        or preflight_index < 0
        or paper_branch_index > preflight_index
    ):
        errors.append(
            "fresh-output validation is not dominated by paper-grade branch"
        )
    if (
        "$(SRCROOT)/Blackhole/Sources/Render/Core/"
        "ScientificOutputQuarantine.swift"
        not in source_list
    ):
        errors.append("product source aggregate omits quarantine helper")
    source_entries = source_list.splitlines()
    if source_entries != sorted(set(source_entries)):
        errors.append(
            "renderer product source list is not canonical sorted unique"
        )
    return errors


HARNESS = r"""
import Foundation
import CryptoKit
import Darwin

enum HarnessFailure: Error {
    case failed(String)
}

func require(
    _ condition: @autoclosure () throws -> Bool,
    _ message: String
) throws {
    if try !condition() {
        throw HarnessFailure.failed(message)
    }
}

func writeBytes(_ path: String, _ bytes: [UInt8]) throws {
    let created = FileManager.default.createFile(
        atPath: path,
        contents: Data(bytes)
    )
    try require(created, "failed to create " + path)
}

func sha256(_ bytes: [UInt8]) -> String {
    SHA256.hash(data: Data(bytes)).map {
        String(format: "%02x", $0)
    }.joined()
}

@main
struct ScientificOutputQuarantineHarness {
    static func main() throws {
        let root = URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent(
                "blackhole-scientific-output-quarantine-" +
                UUID().uuidString.lowercased(),
                isDirectory: true
            )
        try FileManager.default.createDirectory(
            at: root,
            withIntermediateDirectories: false,
            attributes: [.posixPermissions: 0o700]
        )
        defer {
            try? FileManager.default.removeItem(at: root)
        }
        _ = chmod(root.path, 0o700)

        let collision = root.appendingPathComponent("render.collision64").path
        let hdr = root.appendingPathComponent("render.hdr32").path
        let image = root.appendingPathComponent("render.png").path
        try ScientificOutputQuarantine.validateFreshPaperGradeOutputs(
            collisionPath: collision,
            hdr32Path: hdr,
            imagePath: image
        )

        let fixtures: [(String, String, [UInt8])] = [
            ("collision64", collision, [1, 2, 3, 4, 5]),
            ("hdr32", hdr, [6, 7, 8, 9]),
            ("image", image, [10, 11, 12]),
            ("physicsMetadata", hdr + ".json", Array("physics".utf8)),
            (
                "exposureDiagnostics",
                image + ".exposure_debug.json",
                Array("exposure".utf8)
            ),
        ]
        for (_, path, bytes) in fixtures {
            try writeBytes(path, bytes)
        }
        let happyRunID = "happy-run"
        let happy = try ScientificOutputQuarantine.quarantine(
            artifacts: fixtures.map {
                ScientificQuarantineArtifact(
                    label: $0.0,
                    requestedPath: $0.1
                )
            },
            runID: happyRunID
        )
        try require(
            happy.status == "QUARANTINED-INCOMPLETE-SCOPED",
            "happy quarantine status"
        )
        try require(happy.blockers.isEmpty, "happy quarantine blockers")
        for (label, originalPath, bytes) in fixtures {
            try require(
                !FileManager.default.fileExists(atPath: originalPath),
                label + " ordinary path remains"
            )
            guard let record = happy.records[label] else {
                throw HarnessFailure.failed(label + " record missing")
            }
            try require(
                record.requestedPath == originalPath,
                label + " requested path mismatch"
            )
            try require(
                record.path.contains(
                    ScientificOutputQuarantine.namespaceMarker + happyRunID
                ),
                label + " did not enter incomplete namespace"
            )
            try require(
                record.status == "QUARANTINED-HASHED",
                label + " not hashed after quarantine"
            )
            try require(
                record.sizeBytes == UInt64(bytes.count),
                label + " size mismatch"
            )
            try require(
                record.sha256 == sha256(bytes),
                label + " digest mismatch"
            )
            try require(
                try Data(contentsOf: URL(fileURLWithPath: record.path)) ==
                    Data(bytes),
                label + " quarantined bytes mismatch"
            )
        }

        let sidecarBytes = Array(
            "{\"status\":\"INCOMPLETE-SCOPED-CLOSED\"}\n".utf8
        )
        let expectedSidecar =
            try ScientificOutputQuarantine.resultSidecarPath(
                requestedImagePath: image,
                runID: happyRunID
            )
        let actualSidecar =
            try ScientificOutputQuarantine.writeResultSidecarExclusive(
                data: Data(sidecarBytes),
                requestedImagePath: image,
                runID: happyRunID
            )
        try require(actualSidecar == expectedSidecar, "sidecar path mismatch")
        try require(
            try Data(contentsOf: URL(fileURLWithPath: actualSidecar)) ==
                Data(sidecarBytes),
            "sidecar bytes mismatch"
        )
        var duplicateSidecarRejected = false
        do {
            _ = try ScientificOutputQuarantine.writeResultSidecarExclusive(
                data: Data("replacement".utf8),
                requestedImagePath: image,
                runID: happyRunID
            )
        } catch {
            duplicateSidecarRejected = true
        }
        try require(
            duplicateSidecarRejected,
            "exclusive sidecar destination was overwritten"
        )
        try require(
            try Data(contentsOf: URL(fileURLWithPath: actualSidecar)) ==
                Data(sidecarBytes),
            "failed duplicate write changed sidecar"
        )

        let failedCollision =
            root.appendingPathComponent("failed.collision64").path
        let failedHDR = root.appendingPathComponent("failed.hdr32").path
        let failedImage = root.appendingPathComponent("failed.png").path
        try ScientificOutputQuarantine.validateFreshPaperGradeOutputs(
            collisionPath: failedCollision,
            hdr32Path: failedHDR,
            imagePath: failedImage
        )
        let failedArtifacts: [(String, [UInt8])] = [
            (failedCollision, [13, 14, 15]),
            (failedImage, [16, 17]),
            (failedCollision + ".json", Array("collision-meta".utf8)),
            (failedImage + ".physics.json", Array("image-meta".utf8)),
            (
                failedImage + ".science-result.json",
                Array("ordinary-stale-result".utf8)
            ),
        ]
        for (path, bytes) in failedArtifacts {
            try writeBytes(path, bytes)
        }
        let failedOutcome =
            try ScientificOutputQuarantine
                .quarantinePaperGradeOutputsAfterFailure(
                    collisionPath: failedCollision,
                    hdr32Path: failedHDR,
                    imagePath: failedImage,
                    runID: "failure-run"
                )
        try require(
            failedOutcome.status !=
                "QUARANTINE-INCOMPLETE-FAIL-CLOSED",
            "render-error custody failed"
        )
        for (path, _) in failedArtifacts {
            try require(
                !FileManager.default.fileExists(atPath: path),
                "render-error custody left ordinary path " + path
            )
        }
        try require(
            failedOutcome.records["collision64"]?.status ==
                "QUARANTINED-HASHED" &&
                failedOutcome.records["image"]?.status ==
                    "QUARANTINED-HASHED" &&
                failedOutcome.records["collisionMetadata"]?.status ==
                    "QUARANTINED-HASHED" &&
                failedOutcome.records["imagePhysicsMetadata"]?.status ==
                    "QUARANTINED-HASHED" &&
                failedOutcome.records["ordinaryScienceResult"]?.status ==
                    "QUARANTINED-HASHED",
            "render-error custody records are incomplete"
        )
        let failedManifest =
            try ScientificOutputQuarantine
                .writeRenderFailureCustodyManifestExclusive(
                    outcome: failedOutcome,
                    requestedImagePath: failedImage
                )
        try require(
            failedManifest.contains(
                ScientificOutputQuarantine.namespaceMarker +
                    "failure-run.render-failure-custody.json"
            ),
            "failed-render manifest is outside incomplete namespace"
        )
        let failedManifestObject = try JSONSerialization.jsonObject(
            with: Data(
                contentsOf: URL(fileURLWithPath: failedManifest)
            )
        ) as! [String: Any]
        try require(
            failedManifestObject["schema"] as? String ==
                "blackhole-scientific-render-failure-custody-v1" &&
                failedManifestObject["status"] as? String ==
                    "RENDER-FAILED-QUARANTINED" &&
                failedManifestObject["fullRendererPromotion"] as? Bool ==
                    false &&
                failedManifestObject[
                    "wholeRendererPromotionAllowed"
                ] as? Bool == false,
            "failed-render custody manifest overclaims completion"
        )

        let collisionSource = root.appendingPathComponent("collision.bin").path
        let collisionSentinel = collisionSource +
            ScientificOutputQuarantine.namespaceMarker + "collision-run"
        try writeBytes(collisionSource, [21, 22, 23])
        try writeBytes(collisionSentinel, [99, 98, 97])
        let collisionOutcome = try ScientificOutputQuarantine.quarantine(
            artifacts: [
                ScientificQuarantineArtifact(
                    label: "collisionCase",
                    requestedPath: collisionSource
                )
            ],
            runID: "collision-run"
        )
        let collisionRecord = collisionOutcome.records["collisionCase"]!
        try require(
            !FileManager.default.fileExists(atPath: collisionSource),
            "destination collision left ordinary source"
        )
        try require(
            collisionRecord.path != collisionSentinel &&
                collisionRecord.path.contains(".recovery."),
            "destination collision did not roll forward to recovery"
        )
        try require(
            try Data(
                contentsOf: URL(fileURLWithPath: collisionSentinel)
            ) == Data([99, 98, 97]),
            "destination collision overwrote sentinel"
        )
        try require(
            collisionOutcome.blockers.contains(
                "COLLISIONCASE_PRIMARY_QUARANTINE_MOVE_FAILED"
            ),
            "destination collision was not recorded"
        )

        let symlinkTarget = root.appendingPathComponent("target.bin").path
        let symlinkSource = root.appendingPathComponent("symlink.png").path
        try writeBytes(symlinkTarget, [31, 32, 33])
        try require(
            symlink(symlinkTarget, symlinkSource) == 0,
            "failed to create source symlink"
        )
        let symlinkOutcome = try ScientificOutputQuarantine.quarantine(
            artifacts: [
                ScientificQuarantineArtifact(
                    label: "symlinkCase",
                    requestedPath: symlinkSource
                )
            ],
            runID: "symlink-run"
        )
        let symlinkRecord = symlinkOutcome.records["symlinkCase"]!
        var symlinkStat = stat()
        let symlinkMovedAsSymlink = symlinkRecord.path.withCString {
            lstat($0, &symlinkStat) == 0 &&
                (symlinkStat.st_mode & S_IFMT) == S_IFLNK
        }
        try require(
            !FileManager.default.fileExists(atPath: symlinkSource),
            "source symlink ordinary path remains"
        )
        try require(symlinkMovedAsSymlink, "source symlink was followed")
        try require(
            try Data(contentsOf: URL(fileURLWithPath: symlinkTarget)) ==
                Data([31, 32, 33]),
            "source symlink target changed"
        )
        try require(
            symlinkRecord.sha256.isEmpty &&
                symlinkRecord.status ==
                    "QUARANTINED-NONREGULAR-INVALID",
            "symlink received a valid artifact record"
        )

        let hardlinkSource =
            root.appendingPathComponent("hardlink-source.bin").path
        let hardlinkAlias =
            root.appendingPathComponent("hardlink-alias.bin").path
        try writeBytes(hardlinkSource, [34, 35, 36])
        try require(
            link(hardlinkSource, hardlinkAlias) == 0,
            "failed to create hardlink mutation"
        )
        let hardlinkOutcome = try ScientificOutputQuarantine.quarantine(
            artifacts: [
                ScientificQuarantineArtifact(
                    label: "hardlinkCase",
                    requestedPath: hardlinkSource
                )
            ],
            runID: "hardlink-run"
        )
        let hardlinkRecord = hardlinkOutcome.records["hardlinkCase"]!
        try require(
            !FileManager.default.fileExists(atPath: hardlinkSource),
            "hardlink primary ordinary path remains"
        )
        try require(
            hardlinkOutcome.status ==
                "QUARANTINE-INCOMPLETE-FAIL-CLOSED" &&
                hardlinkOutcome.blockers.contains(
                    "HARDLINKCASE_SOURCE_LINK_COUNT_NOT_ONE"
                ) &&
                hardlinkRecord.sha256.isEmpty &&
                hardlinkRecord.status ==
                    "QUARANTINED-LINKED-INVALID",
            "multiply-linked artifact was accepted as hashed evidence"
        )

        let partialA = root.appendingPathComponent("partial-a.bin").path
        let partialMissing =
            root.appendingPathComponent("partial-missing.bin").path
        let partialB = root.appendingPathComponent("partial-b.bin").path
        try writeBytes(partialA, [41, 42])
        try writeBytes(partialB, [43, 44])
        let partial = try ScientificOutputQuarantine.quarantine(
            artifacts: [
                ScientificQuarantineArtifact(
                    label: "partialA",
                    requestedPath: partialA
                ),
                ScientificQuarantineArtifact(
                    label: "partialMissing",
                    requestedPath: partialMissing
                ),
                ScientificQuarantineArtifact(
                    label: "partialB",
                    requestedPath: partialB
                ),
            ],
            runID: "partial-run"
        )
        try require(
            !FileManager.default.fileExists(atPath: partialA) &&
                !FileManager.default.fileExists(atPath: partialB),
            "partial failure stopped roll-forward quarantine"
        )
        try require(
            partial.records["partialA"]?.status == "QUARANTINED-HASHED" &&
                partial.records["partialB"]?.status ==
                    "QUARANTINED-HASHED" &&
                partial.records["partialMissing"]?.status == "MISSING",
            "partial records are inaccurate"
        )

        let existingCollision =
            root.appendingPathComponent("existing.collision64").path
        let freshHDR = root.appendingPathComponent("fresh.hdr32").path
        let freshImage = root.appendingPathComponent("fresh.png").path
        try writeBytes(existingCollision, [51])
        var existingRejected = false
        do {
            try ScientificOutputQuarantine.validateFreshPaperGradeOutputs(
                collisionPath: existingCollision,
                hdr32Path: freshHDR,
                imagePath: freshImage
            )
        } catch {
            existingRejected = true
        }
        try require(existingRejected, "existing output was accepted")
        try require(
            try Data(
                contentsOf: URL(fileURLWithPath: existingCollision)
            ) == Data([51]),
            "fresh-output validation changed existing output"
        )

        let realParent = root.appendingPathComponent(
            "real-parent",
            isDirectory: true
        )
        try FileManager.default.createDirectory(
            at: realParent,
            withIntermediateDirectories: false,
            attributes: [.posixPermissions: 0o700]
        )
        let linkedParent = root.appendingPathComponent(
            "linked-parent",
            isDirectory: true
        )
        try require(
            symlink(realParent.path, linkedParent.path) == 0,
            "failed to create parent symlink"
        )
        var symlinkParentRejected = false
        do {
            try ScientificOutputQuarantine.validateFreshPaperGradeOutputs(
                collisionPath:
                    linkedParent.appendingPathComponent("a").path,
                hdr32Path:
                    linkedParent.appendingPathComponent("b").path,
                imagePath:
                    linkedParent.appendingPathComponent("c").path
            )
        } catch {
            symlinkParentRejected = true
        }
        try require(
            symlinkParentRejected,
            "symlinked paper-grade output parent was accepted"
        )

        print(
            "{\"status\":\"PASS\",\"completionOpened\":false," +
            "\"ordinaryPathsRemain\":false}"
        )
    }
}
"""

EMERGENCY_HARNESS = r"""
import Foundation
import CryptoKit
import Darwin

enum EmergencyHarnessFailure: Error {
    case failed(String)
}

func requireEmergency(
    _ condition: @autoclosure () throws -> Bool,
    _ message: String
) throws {
    if try !condition() {
        throw EmergencyHarnessFailure.failed(message)
    }
}

func emergencySHA256(_ bytes: [UInt8]) -> String {
    SHA256.hash(data: Data(bytes)).map {
        String(format: "%02x", $0)
    }.joined()
}

@main
struct ScientificOutputEmergencyQuarantineHarness {
    static func main() throws {
        let root = URL(fileURLWithPath: NSTemporaryDirectory())
            .appendingPathComponent(
                "blackhole-emergency-quarantine-" +
                UUID().uuidString.lowercased(),
                isDirectory: true
            )
        try FileManager.default.createDirectory(
            at: root,
            withIntermediateDirectories: false,
            attributes: [.posixPermissions: 0o700]
        )
        defer {
            try? FileManager.default.removeItem(at: root)
        }
        _ = chmod(root.path, 0o700)
        let fixtures: [(String, String, [UInt8])] = [
            (
                "first",
                root.appendingPathComponent("first.bin").path,
                [61, 62, 63]
            ),
            (
                "second",
                root.appendingPathComponent("second.bin").path,
                [64, 65, 66, 67]
            ),
            (
                "third",
                root.appendingPathComponent("third.bin").path,
                [68, 69]
            ),
        ]
        for (_, path, bytes) in fixtures {
            try requireEmergency(
                FileManager.default.createFile(
                    atPath: path,
                    contents: Data(bytes)
                ),
                "failed to create emergency fixture"
            )
        }
        let outcome = try ScientificOutputQuarantine.quarantine(
            artifacts: fixtures.map {
                ScientificQuarantineArtifact(
                    label: $0.0,
                    requestedPath: $0.1
                )
            },
            runID: "forced-total-rename-failure"
        )
        for (label, originalPath, bytes) in fixtures {
            try requireEmergency(
                !FileManager.default.fileExists(atPath: originalPath),
                label + " ordinary path survived total rename failure"
            )
            guard let record = outcome.records[label] else {
                throw EmergencyHarnessFailure.failed(label + " record missing")
            }
            try requireEmergency(
                record.status == "QUARANTINED-HASHED-EMERGENCY",
                label + " was not copied to emergency quarantine"
            )
            try requireEmergency(
                record.path.contains(
                    "/blackhole-incomplete-scoped."
                ),
                label + " emergency path is not explicitly incomplete"
            )
            try requireEmergency(
                record.sha256 == emergencySHA256(bytes) &&
                    record.sizeBytes == UInt64(bytes.count),
                label + " emergency digest mismatch"
            )
            try requireEmergency(
                try Data(
                    contentsOf: URL(fileURLWithPath: record.path)
                ) == Data(bytes),
                label + " emergency bytes mismatch"
            )
            let emergencyDirectory = URL(
                fileURLWithPath: record.path
            ).deletingLastPathComponent()
            try? FileManager.default.removeItem(at: emergencyDirectory)
        }
        print(
            "{\"status\":\"PASS\",\"forcedRenameFailures\":3," +
            "\"ordinaryPathsRemain\":false,\"evidencePreserved\":true}"
        )
    }
}
"""


def compile_harness(
    helper: Path,
    harness: Path,
    executable: Path,
    *,
    env: dict[str, str],
) -> subprocess.CompletedProcess[str]:
    prefix, swift_env = swift_compile_prefix()
    merged_env = env.copy()
    merged_env.update(swift_env)
    return run(
        [
            *prefix,
            str(helper),
            str(harness),
            "-o",
            str(executable),
        ],
        env=merged_env,
    )


def main() -> int:
    report_dir = Path(
        os.environ.get(
            "BH_SCIENTIFIC_OUTPUT_QUARANTINE_OUT",
            "/private/tmp/bh_scientific_output_quarantine",
        )
    )
    shutil.rmtree(report_dir, ignore_errors=True)
    report_dir.mkdir(parents=True, mode=0o700)
    helper_source = QUARANTINE_SWIFT.read_text(encoding="utf-8")
    outputs_source = OUTPUTS_SWIFT.read_text(encoding="utf-8")
    app_source = APP_MAIN_SWIFT.read_text(encoding="utf-8")
    source_list = SOURCE_LIST.read_text(encoding="utf-8")
    source_hashes_before = {
        "helper": hashlib.sha256(helper_source.encode()).hexdigest(),
        "resultProducer": hashlib.sha256(
            outputs_source.encode()
        ).hexdigest(),
        "appMain": hashlib.sha256(app_source.encode()).hexdigest(),
        "sourceList": hashlib.sha256(source_list.encode()).hexdigest(),
    }
    checks: dict[str, bool] = {}
    details: dict[str, object] = {}
    env = os.environ.copy()

    try:
        errors = source_contract_errors(
            helper_source,
            outputs_source,
            app_source,
            source_list,
        )
        check(not errors, "; ".join(errors))
        checks["production_source_contract"] = True

        harness = report_dir / "ScientificOutputQuarantineHarness.swift"
        harness.write_text(HARNESS, encoding="utf-8")
        executable = report_dir / "scientific_output_quarantine_harness"
        compilation = compile_harness(
            QUARANTINE_SWIFT,
            harness,
            executable,
            env=env,
        )
        check(
            compilation.returncode == 0,
            "Swift quarantine harness compilation failed:\n"
            + compilation.stderr,
        )
        checks["swift_typecheck_and_link"] = True
        baseline = run([str(executable)], env=env)
        check(
            baseline.returncode == 0,
            "Swift quarantine harness failed:\n"
            + baseline.stdout
            + baseline.stderr,
        )
        baseline_payload = json.loads(baseline.stdout)
        check(
            baseline_payload.get("status") == "PASS"
            and baseline_payload.get("completionOpened") is False
            and baseline_payload.get("ordinaryPathsRemain") is False,
            "Swift quarantine harness returned an invalid result",
        )
        checks["runtime_quarantine_adversarial_matrix"] = True

        rename_function_start = helper_source.find(
            "    private static func renameExclusive("
        )
        rename_function_end = helper_source.find(
            "    private static func unlinkEntry(",
            rename_function_start,
        )
        check(
            rename_function_start >= 0
            and rename_function_end > rename_function_start,
            "failed to locate renameExclusive for fault injection",
        )
        forced_failure_function = """    private static func renameExclusive(
        parentDescriptor: Int32,
        sourceLeaf: String,
        destinationLeaf: String
    ) -> Bool {
        false
    }

"""
        forced_failure_source = (
            helper_source[:rename_function_start]
            + forced_failure_function
            + helper_source[rename_function_end:]
        )
        forced_failure_helper = (
            report_dir / "ForcedRenameFailureScientificOutputQuarantine.swift"
        )
        forced_failure_helper.write_text(
            forced_failure_source,
            encoding="utf-8",
        )
        emergency_harness = report_dir / "EmergencyQuarantineHarness.swift"
        emergency_harness.write_text(EMERGENCY_HARNESS, encoding="utf-8")
        emergency_executable = report_dir / "emergency_quarantine_harness"
        emergency_compilation = compile_harness(
            forced_failure_helper,
            emergency_harness,
            emergency_executable,
            env=env,
        )
        check(
            emergency_compilation.returncode == 0,
            "forced-rename-failure harness did not compile:\n"
            + emergency_compilation.stderr,
        )
        emergency_runtime = run([str(emergency_executable)], env=env)
        check(
            emergency_runtime.returncode == 0,
            "forced total rename failure left ordinary output or lost "
            "evidence:\n"
            + emergency_runtime.stdout
            + emergency_runtime.stderr,
        )
        emergency_payload = json.loads(emergency_runtime.stdout)
        check(
            emergency_payload.get("status") == "PASS"
            and emergency_payload.get("forcedRenameFailures") == 3
            and emergency_payload.get("ordinaryPathsRemain") is False
            and emergency_payload.get("evidencePreserved") is True,
            "forced total rename failure report is invalid",
        )
        checks["total_rename_failure_emergency_roll_forward"] = True

        mutated_helper = report_dir / "MutatedScientificOutputQuarantine.swift"
        mutated_source = helper_source.replace(
            "UInt32(RENAME_EXCL)",
            "UInt32(0)",
        )
        check(
            mutated_source != helper_source,
            "RENAME_EXCL mutation did not apply",
        )
        mutated_helper.write_text(mutated_source, encoding="utf-8")
        mutated_executable = report_dir / "mutated_quarantine_harness"
        mutated_compilation = compile_harness(
            mutated_helper,
            harness,
            mutated_executable,
            env=env,
        )
        check(
            mutated_compilation.returncode == 0,
            "mutated Swift helper did not compile:\n"
            + mutated_compilation.stderr,
        )
        mutated_runtime = run([str(mutated_executable)], env=env)
        check(
            mutated_runtime.returncode != 0,
            "removing RENAME_EXCL did not fail the overwrite mutation gate",
        )
        checks["rename_exclusive_mutation_rejected"] = True

        hardlink_mutated_source = helper_source
        for original, replacement in (
            ("before.st_nlink == 1", "true"),
            ("after.st_nlink == 1", "true"),
            ("sourceStat.st_nlink != 1", "false"),
            ("sourceStat.st_nlink == 1", "true"),
            ("movedStat.st_nlink == 1", "true"),
        ):
            check(
                original in hardlink_mutated_source,
                f"hardlink mutation target missing: {original}",
            )
            hardlink_mutated_source = hardlink_mutated_source.replace(
                original,
                replacement,
            )
        hardlink_mutated_helper = (
            report_dir / "HardlinkMutatedScientificOutputQuarantine.swift"
        )
        hardlink_mutated_helper.write_text(
            hardlink_mutated_source,
            encoding="utf-8",
        )
        hardlink_mutated_executable = (
            report_dir / "hardlink_mutated_quarantine_harness"
        )
        hardlink_mutated_compilation = compile_harness(
            hardlink_mutated_helper,
            harness,
            hardlink_mutated_executable,
            env=env,
        )
        check(
            hardlink_mutated_compilation.returncode == 0,
            "hardlink-mutated helper did not compile:\n"
            + hardlink_mutated_compilation.stderr,
        )
        hardlink_mutated_runtime = run(
            [str(hardlink_mutated_executable)],
            env=env,
        )
        check(
            hardlink_mutated_runtime.returncode != 0,
            "removing single-link custody gates did not fail the "
            "hardlink mutation test",
        )
        checks["hardlink_mutation_rejected"] = True

        guard_mutation = outputs_source.replace(
            "guard meta.scienceCertificationRequested else { return }",
            "guard false else { return }",
        )
        completion_mutation = outputs_source.replace(
            'status: "INCOMPLETE-SCOPED-CLOSED"',
            'status: "COMPLETED"',
        )
        quarantine_call_mutation = outputs_source.replace(
            "ScientificOutputQuarantine.quarantine(",
            "ScientificOutputQuarantine.disabledQuarantine(",
        )
        for name, candidate in (
            ("paper_grade_guard", guard_mutation),
            ("completion_status", completion_mutation),
            ("quarantine_call", quarantine_call_mutation),
        ):
            mutation_errors = source_contract_errors(
                helper_source,
                candidate,
                app_source,
                source_list,
            )
            check(
                mutation_errors,
                f"{name} mutation was not rejected",
            )
        fallback_mutation = app_source.replace(
            ".quarantinePaperGradeOutputsAfterFailure(",
            ".disabledPaperGradeFailureQuarantine(",
        )
        check(
            fallback_mutation != app_source
            and source_contract_errors(
                helper_source,
                outputs_source,
                fallback_mutation,
                source_list,
            ),
            "render-error quarantine mutation was not rejected",
        )
        manifest_mutation = app_source.replace(
            ".writeRenderFailureCustodyManifestExclusive(",
            ".disabledRenderFailureCustodyManifest(",
        )
        check(
            manifest_mutation != app_source
            and source_contract_errors(
                helper_source,
                outputs_source,
                manifest_mutation,
                source_list,
            ),
            "render-error custody manifest mutation was not rejected",
        )
        parent_identity_mutation = helper_source.replace(
            "reopenedStat.st_dev == parent.device",
            "true",
        ).replace(
            "reopenedStat.st_ino == parent.inode",
            "true",
        )
        check(
            parent_identity_mutation != helper_source
            and source_contract_errors(
                parent_identity_mutation,
                outputs_source,
                app_source,
                source_list,
            ),
            "parent path identity mutation was not rejected",
        )
        digest_mutation = helper_source.replace(
            "digest.sha256 == expectedSHA256",
            "true",
        )
        check(
            digest_mutation != helper_source
            and source_contract_errors(
                digest_mutation,
                outputs_source,
                app_source,
                source_list,
            ),
            "result-sidecar digest mutation was not rejected",
        )
        checks["static_completion_and_scope_mutations_rejected"] = True

        source_hashes_after = {
            "helper": hashlib.sha256(
                QUARANTINE_SWIFT.read_bytes()
            ).hexdigest(),
            "resultProducer": hashlib.sha256(
                OUTPUTS_SWIFT.read_bytes()
            ).hexdigest(),
            "appMain": hashlib.sha256(
                APP_MAIN_SWIFT.read_bytes()
            ).hexdigest(),
            "sourceList": hashlib.sha256(
                SOURCE_LIST.read_bytes()
            ).hexdigest(),
        }
        check(
            source_hashes_after == source_hashes_before,
            "production quarantine sources changed during validation",
        )
        checks["production_sources_stable_during_run"] = True

        report = {
            "schema": "blackhole-scientific-output-quarantine-validation-v1",
            "status": "PASS",
            "scientificPromotionGranted": False,
            "completionOpened": False,
            "checks": checks,
            "runtime": baseline_payload,
            "sourceSHA256": source_hashes_after,
        }
        report_path = report_dir / "scientific_output_quarantine_validation.json"
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 0
    except (
        ValidationError,
        OSError,
        subprocess.SubprocessError,
        json.JSONDecodeError,
    ) as error:
        details["error"] = str(error)
        report = {
            "schema": "blackhole-scientific-output-quarantine-validation-v1",
            "status": "FAIL",
            "scientificPromotionGranted": False,
            "completionOpened": False,
            "checks": checks,
            "details": details,
        }
        report_path = report_dir / "scientific_output_quarantine_validation.json"
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
