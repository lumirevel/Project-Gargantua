#!/usr/bin/env python3
"""Adversarial validation for first-byte scientific output staging.

This validator is intentionally scoped.  It proves that the current
``ScientificOutputTransaction`` keeps admitted-render artifacts away from the
ordinary requested paths, binds retries to one deterministic run identity, and
fails closed for common path-identity and file-type attacks.  It does not claim
that an incomplete attempt survives arbitrary power loss, and it never opens
scientific completion or promotion.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
TRANSACTION_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "ScientificOutputTransaction.swift"
)
RESOLVED_CONFIG_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Core"
    / "Config"
    / "ResolvedRenderConfig.swift"
)
APP_MAIN_SWIFT = ROOT / "Blackhole" / "Sources" / "App" / "AppMain.swift"
PRODUCT_PAIR_SWIFT = (
    ROOT / "Blackhole" / "Sources" / "App" / "RendererProductPair.swift"
)
RESOURCES_SWIFT = (
    ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "Resources.swift"
)
EXECUTION_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderExecution.swift"
)
TRACE_COMPLETION_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Trace"
    / "RenderTraceCompletion.swift"
)
COMPOSE_PHASE_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposePhase.swift"
)
OUTPUTS_SWIFT = (
    ROOT / "Blackhole" / "Sources" / "Render" / "Core" / "RenderOutputs.swift"
)
RESOURCE_POLICY_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderResourcePolicy.swift"
)
TRACE_COMPLETION_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Trace"
    / "RenderTraceCompletion.swift"
)
COMPOSE_PHASE_SWIFT = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposePhase.swift"
)
COMPOSE_SWIFTS = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposeFullGPUPhase.swift",
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposeHDRIntermediatePhase.swift",
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposeLegacyPhase.swift",
)
SOURCE_LIST = ROOT / "scripts" / "renderer_product_pair_inputs.xcfilelist"


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(
    command: list[str],
    *,
    env: dict[str, str],
    timeout: float = 180.0,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=timeout,
    )


def source_contract_errors(sources: dict[str, str]) -> list[str]:
    errors: list[str] = []

    def require(label: str, token: str, key: str) -> None:
        if token not in sources[key]:
            errors.append(f"{label}: missing {token!r} in {key}")

    require(
        "transaction source list",
        "$(SRCROOT)/Blackhole/Sources/Render/Core/"
        "ScientificOutputTransaction.swift",
        "sourceList",
    )
    if (
        sources["sourceList"].count(
            "$(SRCROOT)/Blackhole/Sources/Render/Core/"
            "ScientificOutputTransaction.swift"
        )
        != 1
    ):
        errors.append("transaction source-list entry is not unique")
    for token in (
        "static let schema = \"blackhole-scientific-output-transaction-v1\"",
        "case incompleteClosed",
        "SecRandomCopyBytes(",
        "runBinding.requestedOutputs == requestedPaths",
        "Set(entries.map(\\.device)).count == 1",
        "private static func filesystemCollisionKey(",
        "private static func pathIsWithinReservedNamespace(",
        "!pathIsWithinReservedNamespace(",
        "acl_get_fd_np(",
        "O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC",
        "O_RDONLY | O_NOFOLLOW | O_CLOEXEC",
        "fstatat(",
        "AT_SYMLINK_NOFOLLOW",
        "O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC",
        "UInt32(RENAME_EXCL)",
        "(value.st_mode & unsafeWriteMask) == 0",
        "(value.st_mode & mode_t(0o077)) == 0",
        "func validateOutputIsolation() throws",
        "func validateStagingIdentity() throws",
        "func openPrimaryArtifactExclusive(",
        "O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC",
        "func writeMetadataArtifactExclusive(",
        "O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC",
        "before.st_nlink == 1",
        "after.st_nlink == 1",
        "func validateDirectoryEntryIdentity(",
        "transactionCreatedArtifactIdentities[",
        "expectedIdentity:\n"
        "                transactionCreatedArtifactIdentities[\n"
        "                    artifact.executionPath\n"
        "                ]",
        "func writeIncompleteResultExclusive(data: Data) throws",
        "\"RUNTIME_NULL_INVARIANT_SUMMARY_UNAVAILABLE\"",
        "\"RUNTIME_DEVICE_IDENTITY_ATTESTATION_UNAVAILABLE\"",
        "\"CONTENT_ADDRESSED_RESULT_SEAL_UNAVAILABLE\"",
        "\"RESULT_SIGNATURE_AND_INDEPENDENT_VERIFICATION_UNAVAILABLE\"",
        "aliasesPublished: false",
        "resultSigned: false",
        "fullRendererPromotion: false",
        "wholeRendererPromotionAllowed: false",
        "terminalStateOnCommit: State? = nil",
        "if let terminalStateOnCommit {",
        "state = terminalStateOnCommit",
        "terminalStateOnCommit: .incompleteClosed",
        "private var terminalJournalPath: String?",
        "terminalJournalPath = publishedPath",
        "terminalJournalDurabilityConfirmed = true",
        "var terminalJournalDurabilityIsConfirmed: Bool",
        "private var retainedPrimaryHandles = [FileHandle]()",
        "retainedPrimaryHandles.append(handle)",
        "closeRetainedPrimaryHandles()",
    ):
        require("transaction fail-closed contract", token, "transaction")
    for token in (
        "scientificOutputTransaction?.executionPaths.collision64 ?? outPath",
        "scientificOutputTransaction?.executionPaths.hdr32 ?? linear32OutPath",
        "scientificOutputTransaction?.executionPaths.image ?? imageOutPath",
        "var scientificOutputTransaction: ScientificOutputTransaction? = nil",
    ):
        require("resolved execution-path indirection", token, "resolvedConfig")
    for token in (
        "try ScientificOutputTransaction.begin(",
        "resolvedConfig.scientificOutputTransaction =",
        "preTransactionResolvedConfigSHA256",
        "postTransactionResolvedConfigSHA256",
        "scientificOutputPreviousUmask = Darwin.umask(0o077)",
        "_ = Darwin.umask(previous)",
        "try Renderer.render(",
        "try transaction.closeIncompleteAfterFailure(",
        ".terminalJournalDurabilityIsConfirmed",
    ):
        require("application transaction lifecycle", token, "appMain")
    begin_index = sources["appMain"].find(
        "try ScientificOutputTransaction.begin("
    )
    render_index = sources["appMain"].find("try Renderer.render(")
    if not (0 <= begin_index < render_index):
        errors.append("transaction is not attached before renderer execution")
    for token in (
        "config.executionOutPath",
        "config.executionLinear32OutPath",
        "scientificTransaction.openPrimaryArtifactExclusive(",
    ):
        require("primary output staging", token, "resources")
    for token in (
        "config.scientificOutputTransaction != nil",
        "forUpdating: frameResources.linearOutputURL",
        "forUpdating: frameResources.outputURL",
    ):
        require("paper-only dual primary sinks", token, "execution")
    require(
        "paper-only collision write beside HDR32",
        "if !input.discardCollisionOutput,\n"
        "               let outHandle = input.outHandle",
        "traceCompletion",
    )
    require(
        "compose reads retained primary descriptors",
        "F_DUPFD_CLOEXEC",
        "composePhase",
    )
    for token in (
        "outPath: config.executionOutPath",
        "imageOutPath: config.executionImageOutPath",
        "config.executionLinear32OutPath",
        "transaction.openPrimaryArtifactExclusive(",
        "!plan.flags.effectiveUseInMemoryCollisions &&\n"
        "            !plan.flags.effectiveDiscardCollisionOutput &&\n"
        "            (\n"
        "                !plan.flags.effectiveUseLinear32Intermediate ||\n"
        "                config.scientificOutputTransaction != nil\n"
        "            ) {",
        "collisionInputHandle: outHandle",
        "linearInputHandle: linearOutHandle",
    ):
        require("metadata output staging", token, "execution")
    for token in (
        # One collision record format since the lite record was retired.
        "var collisionStorageSize: Int {",
        "count * MemoryLayout<CollisionInfo>.stride",
    ):
        require(
            "paper-grade collision64 width",
            token,
            "resourcePolicy",
        )
    for token in (
        "if !input.discardCollisionOutput,\n"
        "               let outHandle = input.outHandle {",
        "linear32 scientific provenance path is ",
        "try outHandle.write(",
        "input.traceStride",
    ):
        require(
            "HDR32 and collision64 dual write",
            token,
            "traceCompletion",
        )
    for token in (
        "func stableComposeReadHandle(",
        "F_DUPFD_CLOEXEC",
        "collisionInputHandle: FileHandle?",
        "linearInputHandle: FileHandle?",
    ):
        require(
            "descriptor-retained compose input",
            token,
            "composePhase",
        )
    for token in (
        "let transaction = config.scientificOutputTransaction",
        "try transaction.inventory(",
        "try transaction.writeIncompleteResultExclusive(",
        "try transaction.writeMetadataArtifactExclusive(",
        'label: "collisionMetadata"',
        'label: "hdr32Metadata"',
        "try writePhysicsMetadata(metaData, to: collisionMetaURL)",
        "try writePhysicsMetadata(metaData, to: hdrMetaURL)",
        "config.scientificOutputTransaction != nil",
        "if meta.scienceCertificationRequested {",
        "object[\"requestedOutputPaths\"] = [",
        "\"collision64\": config.outPath",
        "\"hdr32\": config.linear32OutPath",
        "\"image\": config.imageOutPath",
        "metaData = encodedMeta",
        "status: \"INCOMPLETE-SCOPED-CLOSED\"",
        "aliasesPublished: false",
        "resultSigned: false",
        "fullRendererPromotion: false",
        "wholeRendererPromotionAllowed: false",
    ):
        require("incomplete result closure", token, "outputs")
    for key in ("composeFull", "composeHDR", "composeLegacy"):
        require(
            "image output staging",
            "path: config.executionImageOutPath",
            key,
        )
    for key, token in (
        ("composeHDR", "retainedHandle: input.linearInputHandle"),
        ("composeLegacy", "retainedHandle: input.collisionInputHandle"),
        ("composeLegacy", "try sampleHandle.seek(toOffset: 0)"),
    ):
        require("descriptor-retained compose read", token, key)

    claim_start = sources["productPair"].find(
        "static func resolvedConfigClaimVector("
    )
    claim_end = sources["productPair"].find(
        "static func resolvedConfigSHA256(", claim_start
    )
    if claim_start < 0 or claim_end <= claim_start:
        errors.append("resolved-config claim vector is not inspectable")
    else:
        claim = sources["productPair"][claim_start:claim_end]
        for token in (
            '"outPath": config.outPath',
            '"linear32OutPath": config.linear32OutPath',
            '"imageOutPath": config.imageOutPath',
        ):
            if token not in claim:
                errors.append(
                    f"signed requested path missing from claim vector: {token}"
                )
        for token in (
            "executionOutPath",
            "executionLinear32OutPath",
            "executionImageOutPath",
            "scientificOutputTransaction",
        ):
            if token in claim:
                errors.append(
                    f"staging-only field leaked into signed digest: {token}"
                )

    forbidden = {
        "transaction": (
            'status: "COMPLETED"',
            "aliasesPublished: true",
            "resultSigned: true",
            "wholeRendererPromotionAllowed: true",
            "clonefile(",
        ),
        "outputs": (
            'status: "COMPLETED"',
            "aliasesPublished: true",
            "resultSigned: true",
            "wholeRendererPromotionAllowed: true",
        ),
    }
    for key, tokens in forbidden.items():
        for token in tokens:
            if token in sources[key]:
                errors.append(f"forbidden completion surface {token!r} in {key}")
    return errors


def mutation_rejections(sources: dict[str, str]) -> dict[str, bool]:
    mutations: dict[str, tuple[str, str, str, bool]] = {
        "cross_device_guard_removed": (
            "transaction",
            "Set(entries.map(\\.device)).count == 1",
            "true",
            False,
        ),
        "world_writable_guard_removed": (
            "transaction",
            "(value.st_mode & unsafeWriteMask) == 0",
            "true",
            False,
        ),
        "hardlink_guard_removed": (
            "transaction",
            "before.st_nlink == 1",
            "true",
            True,
        ),
        "staged_symlink_guard_removed": (
            "transaction",
            "O_RDONLY | O_NOFOLLOW | O_CLOEXEC",
            "O_RDONLY | O_CLOEXEC",
            True,
        ),
        "cryptographic_attempt_nonce_removed": (
            "transaction",
            "SecRandomCopyBytes(",
            "/* SecRandom bypass */ (",
            False,
        ),
        "requested_paths_removed_from_run_binding": (
            "transaction",
            "runBinding.requestedOutputs == requestedPaths",
            "true",
            False,
        ),
        "reserved_namespace_disjointness_removed": (
            "transaction",
            "!pathIsWithinReservedNamespace(",
            "false && pathIsWithinReservedNamespace(",
            False,
        ),
        "extended_acl_guard_removed": (
            "transaction",
            "acl_get_fd_np(",
            "nil /* extended ACL inspection bypassed */",
            False,
        ),
        "created_artifact_inode_binding_removed": (
            "transaction",
            "transactionCreatedArtifactIdentities[\n"
            "                    artifact.executionPath\n"
            "                ]",
            "nil",
            False,
        ),
        "compose_readable_primary_removed": (
            "transaction",
            "O_RDWR | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC",
            "O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW | O_CLOEXEC",
            False,
        ),
        "nonpaper_dual_collision_gate_removed": (
            "execution",
            "config.scientificOutputTransaction != nil",
            "true",
            False,
        ),
        "staging_path_leaked_into_signed_digest": (
            "productPair",
            '"outPath": config.outPath',
            '"outPath": config.executionOutPath',
            False,
        ),
        "nonpaper_metadata_fallback_removed": (
            "outputs",
            "metaData = encodedMeta",
            "metaData = Data()",
            False,
        ),
        "alias_publication_opened": (
            "transaction",
            "aliasesPublished: false",
            "aliasesPublished: true",
            True,
        ),
        "terminal_state_transition_removed": (
            "transaction",
            "state = terminalStateOnCommit",
            "/* terminal state transition removed */",
            False,
        ),
        # One 64-byte record format: shrinking collision storage must be caught.
        "paper_grade_collision64_guard_removed": (
            "resourcePolicy",
            "count * MemoryLayout<CollisionInfo>.stride",
            "count * 32",
            False,
        ),
        "hdr_collision_handle_removed": (
            "execution",
            "config.scientificOutputTransaction != nil",
            "false",
            False,
        ),
        "hdr_collision_dual_write_removed": (
            "traceCompletion",
            "if !input.discardCollisionOutput,\n"
            "               let outHandle = input.outHandle {",
            "if false && !input.discardCollisionOutput,\n"
            "               let outHandle = input.outHandle {",
            False,
        ),
        "descriptor_retention_removed": (
            "composePhase",
            "F_DUPFD_CLOEXEC",
            "-1",
            False,
        ),
    }
    results: dict[str, bool] = {}
    for name, (key, before, after, replace_all) in mutations.items():
        check(before in sources[key], f"mutation anchor missing: {name}")
        mutated = dict(sources)
        mutated[key] = mutated[key].replace(
            before, after, -1 if replace_all else 1
        )
        results[name] = bool(source_contract_errors(mutated))
    return results


HARNESS = r"""
import Foundation
import Darwin

enum HarnessError: Error {
    case failed(String)
}

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() {
        throw HarnessError.failed(message)
    }
}

func expectThrow(_ label: String, _ body: () throws -> Void) throws {
    do {
        try body()
        throw HarnessError.failed("\(label) unexpectedly succeeded")
    } catch HarnessError.failed {
        throw HarnessError.failed("\(label) unexpectedly succeeded")
    } catch {
        return
    }
}

func makeDirectory(_ path: String, mode: mode_t = 0o700) throws {
    try FileManager.default.createDirectory(
        atPath: path,
        withIntermediateDirectories: true
    )
    guard chmod(path, mode) == 0 else {
        throw HarnessError.failed("chmod failed for \(path)")
    }
}

func runChmod(_ arguments: [String]) throws {
    let process = Process()
    process.executableURL = URL(fileURLWithPath: "/bin/chmod")
    process.arguments = arguments
    try process.run()
    process.waitUntilExit()
    try require(
        process.terminationStatus == 0,
        "chmod command failed: \(arguments)"
    )
}

func requested(_ parent: String, _ prefix: String) -> ScientificRequestedOutputPaths {
    ScientificRequestedOutputPaths(
        collision64: parent + "/\(prefix)-collision64.bin",
        hdr32: parent + "/\(prefix)-radiance.hdr32",
        image: parent + "/\(prefix)-image.png"
    )
}

func binding(_ paths: ScientificRequestedOutputPaths) -> ScientificRunBindingV1 {
    ScientificRunBindingV1(
        schema: ScientificOutputTransaction.runBindingSchema,
        claimProfile: "test-scoped",
        scopedAllowedClaim: "transaction-test-only",
        sourceRadialWindow: "6M<=r<=80M",
        emissionAngularLaw: "isotropic-test",
        admissionLedgerSHA256: String(repeating: "1", count: 64),
        admissionSignatureSHA256: String(repeating: "2", count: 64),
        productPairManifestSHA256: String(repeating: "3", count: 64),
        executableSHA256: String(repeating: "4", count: 64),
        metalLibrarySHA256: String(repeating: "5", count: 64),
        rendererSourceFileCount: 69,
        rendererSourceAggregateSHA256: String(repeating: "6", count: 64),
        resolvedConfigSchema: "test-resolved-config-v1",
        resolvedConfigSHA256: String(repeating: "7", count: 64),
        packedParamsSchema: "test-packed-params-v1",
        packedParamsFieldCount: 256,
        packedParamsCanonicalSHA256: String(repeating: "8", count: 64),
        requestedOutputs: paths
    )
}

func ordinaryPaths(_ value: ScientificRequestedOutputPaths) -> [String] {
    [
        value.collision64,
        value.hdr32,
        value.image,
        value.collision64 + ".json",
        value.hdr32 + ".json",
        value.image + ".physics.json",
        value.image + ".exposure_debug.json",
        value.image + ".science-result.json",
    ]
}

func assertOrdinaryAbsent(_ value: ScientificRequestedOutputPaths) throws {
    for path in ordinaryPaths(value) {
        try require(
            !FileManager.default.fileExists(atPath: path),
            "ordinary path escaped staging: \(path)"
        )
    }
}

func write(_ bytes: [UInt8], _ path: String) throws {
    try Data(bytes).write(to: URL(fileURLWithPath: path))
}

func statAt(_ path: String) throws -> stat {
    var value = stat()
    try require(lstat(path, &value) == 0, "lstat failed for \(path)")
    return value
}

func artifacts(
    _ transaction: ScientificOutputTransaction
) -> [ScientificStagedArtifact] {
    [
        ScientificStagedArtifact(
            label: "collision64",
            requestedPath: transaction.requestedPaths.collision64,
            executionPath: transaction.executionPaths.collision64
        ),
        ScientificStagedArtifact(
            label: "hdr32",
            requestedPath: transaction.requestedPaths.hdr32,
            executionPath: transaction.executionPaths.hdr32
        ),
        ScientificStagedArtifact(
            label: "image",
            requestedPath: transaction.requestedPaths.image,
            executionPath: transaction.executionPaths.image
        ),
        ScientificStagedArtifact(
            label: "physicsMetadata",
            requestedPath: transaction.requestedPaths.image + ".physics.json",
            executionPath: transaction.executionPaths.image + ".physics.json"
        ),
        ScientificStagedArtifact(
            label: "exposureDiagnostics",
            requestedPath:
                transaction.requestedPaths.image + ".exposure_debug.json",
            executionPath:
                transaction.executionPaths.image + ".exposure_debug.json"
        ),
    ]
}

func normal(_ root: String) throws -> [String: Any] {
    let mainParent = root + "/normal"
    try makeDirectory(mainParent)
    let paths = requested(mainParent, "run")
    let runBinding = binding(paths)
    let deterministicID = try runBinding.deterministicID()
    let transaction = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: runBinding
    )
    try require(transaction.runBindingID == deterministicID, "run binding ID mismatch")
    let standardizedMainParent = URL(
        fileURLWithPath: mainParent,
        isDirectory: true
    ).standardizedFileURL.path
    try require(
        transaction.workDirectoryPath.hasPrefix(
            standardizedMainParent + "/" +
                ScientificOutputTransaction.namespace + "/attempts/"
        ),
        "work directory escaped private namespace: actual=" +
            transaction.workDirectoryPath + " expected-prefix=" +
            standardizedMainParent + "/" +
            ScientificOutputTransaction.namespace + "/attempts/"
    )
    try require(
        transaction.executionPaths.collision64.hasPrefix(
            transaction.workDirectoryPath + "/"
        ),
        "collision execution path escaped work directory"
    )
    try assertOrdinaryAbsent(paths)
    let collisionHandle = try transaction.openPrimaryArtifactExclusive(
        executionPath: transaction.executionPaths.collision64,
        expectedBytes: 4
    )
    try collisionHandle.write(contentsOf: Data([1, 2, 3, 4]))
    try collisionHandle.synchronize()
    let collisionReadDescriptor = dup(collisionHandle.fileDescriptor)
    try require(
        collisionReadDescriptor >= 0,
        "failed to duplicate primary artifact for compose read"
    )
    let collisionReadHandle = FileHandle(
        fileDescriptor: collisionReadDescriptor,
        closeOnDealloc: true
    )
    try collisionReadHandle.seek(toOffset: 0)
    let duplicatedCollisionData =
        try collisionReadHandle.read(upToCount: 4)
    try require(
        duplicatedCollisionData == Data([1, 2, 3, 4]),
        "duplicated primary descriptor is not compose-readable"
    )
    try collisionReadHandle.close()
    try collisionHandle.close()
    let hdrHandle = try transaction.openPrimaryArtifactExclusive(
        executionPath: transaction.executionPaths.hdr32,
        expectedBytes: 3
    )
    try hdrHandle.write(contentsOf: Data([5, 6, 7]))
    try hdrHandle.synchronize()
    try expectThrow("second exclusive primary open") {
        _ = try transaction.openPrimaryArtifactExclusive(
            executionPath: transaction.executionPaths.collision64,
            expectedBytes: 4
        )
    }
    try write([8, 9], transaction.executionPaths.image)
    try transaction.writeMetadataArtifactExclusive(
        data: Data([10, 11]),
        executionPath:
            transaction.executionPaths.image + ".physics.json"
    )
    try transaction.writeMetadataArtifactExclusive(
        data: Data([12]),
        executionPath:
            transaction.executionPaths.image + ".exposure_debug.json"
    )
    let inventory = try transaction.inventory(artifacts: artifacts(transaction))
    try require(inventory.blockers.isEmpty, "complete staged inventory has blockers")
    try require(inventory.records.count == 5, "staged inventory count mismatch")
    try require(
        inventory.records["collision64"]?.sizeBytes == 4,
        "collision inventory size mismatch"
    )
    try require(
        inventory.records.values.allSatisfy {
            $0.status == "STAGED-HASHED-INCOMPLETE"
                && $0.sha256.count == 64
        },
        "inventory did not hash every artifact"
    )
    let workStat = try statAt(transaction.workDirectoryPath)
    let requestedParentStat = try statAt(mainParent)
    try require(
        workStat.st_dev == requestedParentStat.st_dev &&
            (workStat.st_mode & mode_t(0o077)) == 0,
        "work directory is not private and same-device"
    )
    for record in inventory.records.values {
        let value = try statAt(record.path)
        try require(
            value.st_nlink == 1 &&
                value.st_dev == workStat.st_dev &&
                (value.st_mode & mode_t(0o077)) == 0,
            "staged artifact is not private, single-link, and same-device"
        )
    }
    let result = Data("{\"status\":\"INCOMPLETE-SCOPED-CLOSED\"}".utf8)
    let resultPath = try transaction.writeIncompleteResultExclusive(data: result)
    try require(
        resultPath == transaction.incompleteResultPath,
        "incomplete result path mismatch"
    )
    try require(
        FileManager.default.fileExists(atPath: resultPath),
        "incomplete result was not journaled"
    )
    try expectThrow("terminal closed retained primary descriptor") {
        try hdrHandle.write(contentsOf: Data([99]))
    }
    let repeatedResultPath =
        try transaction.writeIncompleteResultExclusive(data: result)
    try require(
        repeatedResultPath == resultPath,
        "idempotent result close did not return the committed terminal"
    )
    let failureAfterResultPath = try transaction.closeIncompleteAfterFailure(
        HarnessError.failed("must not publish a second terminal")
    )
    try require(
        failureAfterResultPath == resultPath,
        "failure close did not preserve the first committed terminal"
    )
    try assertOrdinaryAbsent(paths)

    let retry = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: runBinding
    )
    try require(
        retry.runBindingID == transaction.runBindingID,
        "retry changed deterministic run binding"
    )
    try require(
        retry.attemptID != transaction.attemptID,
        "retry reused cryptographic attempt ID"
    )
    _ = try retry.closeIncompleteAfterFailure(
        HarnessError.failed("intentional retry failure")
    )
    try assertOrdinaryAbsent(paths)

    let existingParent = root + "/existing"
    try makeDirectory(existingParent)
    let existingPaths = requested(existingParent, "run")
    try write([1], existingPaths.collision64)
    try expectThrow("pre-existing ordinary output") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: existingPaths,
            runBinding: binding(existingPaths)
        )
    }

    let unsafeParent = root + "/unsafe"
    try makeDirectory(unsafeParent, mode: 0o777)
    let unsafePaths = requested(unsafeParent, "run")
    try expectThrow("world-writable parent") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: unsafePaths,
            runBinding: binding(unsafePaths)
        )
    }
    _ = chmod(unsafeParent, 0o700)

    let aclParent = root + "/extended-acl"
    try makeDirectory(aclParent)
    try runChmod([
        "+a",
        "everyone allow list,search,readattr,readextattr,readsecurity," +
            "file_inherit,directory_inherit",
        aclParent,
    ])
    let aclPaths = requested(aclParent, "run")
    try expectThrow("extended ACL parent") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: aclPaths,
            runBinding: binding(aclPaths)
        )
    }
    try require(
        !FileManager.default.fileExists(
            atPath:
                aclParent + "/" + ScientificOutputTransaction.namespace
        ),
        "extended ACL rejection created the staging namespace"
    )
    try runChmod(["-N", aclParent])

    let realParent = root + "/real-parent"
    let aliasParent = root + "/alias-parent"
    try makeDirectory(realParent)
    try FileManager.default.createSymbolicLink(
        atPath: aliasParent,
        withDestinationPath: realParent
    )
    let aliasPaths = requested(aliasParent, "run")
    try expectThrow("symlink output parent") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: aliasPaths,
            runBinding: binding(aliasPaths)
        )
    }

    let duplicateParent = root + "/duplicate"
    try makeDirectory(duplicateParent)
    let same = duplicateParent + "/same.bin"
    let duplicatePaths = ScientificRequestedOutputPaths(
        collision64: same,
        hdr32: same,
        image: duplicateParent + "/image.png"
    )
    try expectThrow("duplicate ordinary paths") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: duplicatePaths,
            runBinding: binding(duplicatePaths)
        )
    }

    let reservedParent = root + "/reserved-overlap"
    try makeDirectory(reservedParent)
    let reservedRoot =
        reservedParent + "/" + ScientificOutputTransaction.namespace
    let reservedPaths = ScientificRequestedOutputPaths(
        collision64: reservedParent + "/collision.bin",
        hdr32: reservedParent + "/radiance.hdr32",
        image: reservedRoot
    )
    try expectThrow("reserved staging namespace overlap") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: reservedPaths,
            runBinding: binding(reservedPaths)
        )
    }
    try require(
        !FileManager.default.fileExists(atPath: reservedRoot),
        "rejected reserved namespace overlap mutated the ordinary path"
    )

    let uppercaseParent = root + "/reserved-uppercase-overlap"
    try makeDirectory(uppercaseParent)
    let uppercaseReservedRoot =
        uppercaseParent + "/" +
        ScientificOutputTransaction.namespace.uppercased()
    let uppercaseReservedPaths = ScientificRequestedOutputPaths(
        collision64: uppercaseParent + "/collision.bin",
        hdr32: uppercaseParent + "/radiance.hdr32",
        image: uppercaseReservedRoot
    )
    try expectThrow("case-folded reserved staging namespace overlap") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: uppercaseReservedPaths,
            runBinding: binding(uppercaseReservedPaths)
        )
    }
    try require(
        !FileManager.default.fileExists(atPath: uppercaseReservedRoot),
        "case-folded namespace rejection mutated the ordinary path"
    )

    let composedParent = root + "/reserved-unicode-\u{00e9}"
    let decomposedParent = root + "/reserved-unicode-e\u{0301}"
    try makeDirectory(composedParent)
    let unicodeReservedRoot =
        decomposedParent + "/" + ScientificOutputTransaction.namespace
    let unicodeAliasPaths = ScientificRequestedOutputPaths(
        collision64: unicodeReservedRoot,
        hdr32: composedParent + "/radiance.hdr32",
        image: composedParent + "/image.png"
    )
    try expectThrow("Unicode-normalized reserved namespace overlap") {
        _ = try ScientificOutputTransaction.begin(
            requestedPaths: unicodeAliasPaths,
            runBinding: binding(unicodeAliasPaths)
        )
    }
    try require(
        !FileManager.default.fileExists(atPath: unicodeReservedRoot),
        "Unicode-normalized namespace rejection mutated the ordinary path"
    )

    let linkParent = root + "/hardlink"
    try makeDirectory(linkParent)
    let linkPaths = requested(linkParent, "run")
    let linkTransaction = try ScientificOutputTransaction.begin(
        requestedPaths: linkPaths,
        runBinding: binding(linkPaths)
    )
    try write([1, 2, 3], linkTransaction.executionPaths.collision64)
    let extraLink = linkTransaction.workDirectoryPath + "/extra-link.bin"
    guard link(linkTransaction.executionPaths.collision64, extraLink) == 0 else {
        throw HarnessError.failed("failed to create staged hardlink")
    }
    try expectThrow("hardlinked staged artifact") {
        _ = try linkTransaction.inventory(
            artifacts: [
                ScientificStagedArtifact(
                    label: "collision64",
                    requestedPath: linkPaths.collision64,
                    executionPath: linkTransaction.executionPaths.collision64
                )
            ]
        )
    }
    try assertOrdinaryAbsent(linkPaths)

    let replacedParent = root + "/replaced-entry"
    try makeDirectory(replacedParent)
    let replacedPaths = requested(replacedParent, "run")
    let replacedTransaction = try ScientificOutputTransaction.begin(
        requestedPaths: replacedPaths,
        runBinding: binding(replacedPaths)
    )
    let replacedHandle =
        try replacedTransaction.openPrimaryArtifactExclusive(
            executionPath:
                replacedTransaction.executionPaths.collision64,
            expectedBytes: 3
        )
    try replacedHandle.write(contentsOf: Data([1, 2, 3]))
    try replacedHandle.close()
    let displacedPath =
        replacedTransaction.workDirectoryPath + "/displaced-collision.bin"
    try FileManager.default.moveItem(
        atPath: replacedTransaction.executionPaths.collision64,
        toPath: displacedPath
    )
    try write(
        [4, 5, 6],
        replacedTransaction.executionPaths.collision64
    )
    try expectThrow("transaction-created artifact entry replacement") {
        _ = try replacedTransaction.inventory(
            artifacts: [
                ScientificStagedArtifact(
                    label: "collision64",
                    requestedPath: replacedPaths.collision64,
                    executionPath:
                        replacedTransaction.executionPaths.collision64
                )
            ]
        )
    }
    try assertOrdinaryAbsent(replacedPaths)

    let symlinkFileParent = root + "/file-symlink"
    try makeDirectory(symlinkFileParent)
    let symlinkFilePaths = requested(symlinkFileParent, "run")
    let symlinkFileTransaction = try ScientificOutputTransaction.begin(
        requestedPaths: symlinkFilePaths,
        runBinding: binding(symlinkFilePaths)
    )
    try FileManager.default.createSymbolicLink(
        atPath: symlinkFileTransaction.executionPaths.collision64,
        withDestinationPath: "/etc/hosts"
    )
    try expectThrow("symlink staged artifact") {
        _ = try symlinkFileTransaction.inventory(
            artifacts: [
                ScientificStagedArtifact(
                    label: "collision64",
                    requestedPath: symlinkFilePaths.collision64,
                    executionPath:
                        symlinkFileTransaction.executionPaths.collision64
                )
            ]
        )
    }
    try assertOrdinaryAbsent(symlinkFilePaths)

    let swapParent = root + "/swap"
    let movedParent = root + "/swap-held"
    try makeDirectory(swapParent)
    let swapPaths = requested(swapParent, "run")
    let swapTransaction = try ScientificOutputTransaction.begin(
        requestedPaths: swapPaths,
        runBinding: binding(swapPaths)
    )
    try FileManager.default.moveItem(atPath: swapParent, toPath: movedParent)
    try makeDirectory(swapParent)
    try expectThrow("requested parent identity swap") {
        try swapTransaction.validateOutputIsolation()
    }
    try FileManager.default.removeItem(atPath: swapParent)
    try FileManager.default.moveItem(atPath: movedParent, toPath: swapParent)
    try assertOrdinaryAbsent(swapPaths)

    return [
        "status": "PASS",
        "ordinaryPathsRemain": false,
        "completionOpened": false,
        "promotionOpened": false,
        "runBindingStableAcrossRetry": true,
        "attemptIDsDistinct": true,
        "stagingPrivateSameDeviceSingleLink": true,
        "adversarialCases": 12,
        "transactionSchema": ScientificOutputTransaction.schema,
        "runBindingID": transaction.runBindingID,
        "attemptID": transaction.attemptID,
        "retryAttemptID": retry.attemptID,
        "incompleteResultPath": resultPath,
    ]
}

func crash(_ root: String) throws -> Never {
    let parent = root + "/crash"
    try makeDirectory(parent)
    let paths = requested(parent, "run")
    let transaction = try ScientificOutputTransaction.begin(
        requestedPaths: paths,
        runBinding: binding(paths)
    )
    let collisionHandle = try transaction.openPrimaryArtifactExclusive(
        executionPath: transaction.executionPaths.collision64,
        expectedBytes: 4096
    )
    try collisionHandle.write(
        contentsOf: Data(Array(repeating: 0x5a, count: 4096))
    )
    try collisionHandle.synchronize()
    let payload: [String: Any] = [
        "attemptDirectory": transaction.attemptDirectoryPath,
        "stagedCollision": transaction.executionPaths.collision64,
        "ordinaryCollision": paths.collision64,
        "ordinaryHDR32": paths.hdr32,
        "ordinaryImage": paths.image,
    ]
    let data = try JSONSerialization.data(
        withJSONObject: payload,
        options: [.sortedKeys]
    )
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([0x0a]))
    fflush(stdout)
    _exit(77)
}

do {
    guard CommandLine.arguments.count == 3 else {
        throw HarnessError.failed("usage: harness <normal|crash> <root>")
    }
    let mode = CommandLine.arguments[1]
    let root = CommandLine.arguments[2]
    if mode == "crash" {
        try crash(root)
    }
    guard mode == "normal" else {
        throw HarnessError.failed("unknown mode \(mode)")
    }
    let payload = try normal(root)
    let data = try JSONSerialization.data(
        withJSONObject: payload,
        options: [.prettyPrinted, .sortedKeys]
    )
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write(Data([0x0a]))
} catch {
    fputs("HARNESS-FAIL: \(error)\n", stderr)
    exit(1)
}
"""


def main() -> int:
    out_dir = Path(
        os.environ.get(
            "BH_SCIENTIFIC_OUTPUT_TRANSACTION_OUT",
            "/private/tmp/bh_scientific_output_transaction",
        )
    )
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, mode=0o700)
    os.chmod(out_dir, 0o700)
    harness_root = out_dir / "runtime"
    harness_root.mkdir(mode=0o700)
    sources = {
        "transaction": TRANSACTION_SWIFT.read_text(encoding="utf-8"),
        "resolvedConfig": RESOLVED_CONFIG_SWIFT.read_text(encoding="utf-8"),
        "appMain": APP_MAIN_SWIFT.read_text(encoding="utf-8"),
        "productPair": PRODUCT_PAIR_SWIFT.read_text(encoding="utf-8"),
        "resources": RESOURCES_SWIFT.read_text(encoding="utf-8"),
        "execution": EXECUTION_SWIFT.read_text(encoding="utf-8"),
        "traceCompletion": TRACE_COMPLETION_SWIFT.read_text(encoding="utf-8"),
        "composePhase": COMPOSE_PHASE_SWIFT.read_text(encoding="utf-8"),
        "outputs": OUTPUTS_SWIFT.read_text(encoding="utf-8"),
        "resourcePolicy": RESOURCE_POLICY_SWIFT.read_text(encoding="utf-8"),
        "traceCompletion": TRACE_COMPLETION_SWIFT.read_text(encoding="utf-8"),
        "composePhase": COMPOSE_PHASE_SWIFT.read_text(encoding="utf-8"),
        "composeFull": COMPOSE_SWIFTS[0].read_text(encoding="utf-8"),
        "composeHDR": COMPOSE_SWIFTS[1].read_text(encoding="utf-8"),
        "composeLegacy": COMPOSE_SWIFTS[2].read_text(encoding="utf-8"),
        "sourceList": SOURCE_LIST.read_text(encoding="utf-8"),
    }
    source_hashes_before = {
        key: hashlib.sha256(value.encode()).hexdigest()
        for key, value in sources.items()
    }
    checks: dict[str, bool] = {}
    details: dict[str, Any] = {}
    report_path = out_dir / "scientific_output_transaction_validation.json"
    try:
        errors = source_contract_errors(sources)
        check(not errors, "; ".join(errors))
        checks["production_source_contract"] = True
        mutations = mutation_rejections(sources)
        check(
            all(mutations.values()),
            "one or more staging contract mutations were not rejected",
        )
        checks["static_mutation_matrix"] = True
        details["mutationRejections"] = mutations

        harness_path = out_dir / "main.swift"
        harness_path.write_text(HARNESS, encoding="utf-8")
        executable = out_dir / "scientific_output_transaction_harness"
        prefix, swift_env = swift_compile_prefix()
        compilation = run(
            [
                *prefix,
                str(TRANSACTION_SWIFT),
                str(harness_path),
                "-o",
                str(executable),
            ],
            env=swift_env,
        )
        check(
            compilation.returncode == 0,
            "Swift transaction harness compilation failed:\n"
            + compilation.stderr,
        )
        checks["swift_typecheck_and_link"] = True

        normal = run(
            [str(executable), "normal", str(harness_root)],
            env=os.environ.copy(),
            timeout=30.0,
        )
        check(
            normal.returncode == 0,
            "Swift transaction harness failed:\n"
            + normal.stdout
            + normal.stderr,
        )
        normal_payload = json.loads(normal.stdout)
        check(
            normal_payload.get("status") == "PASS"
            and normal_payload.get("ordinaryPathsRemain") is False
            and normal_payload.get("completionOpened") is False
            and normal_payload.get("promotionOpened") is False,
            "normal transaction harness returned an invalid result",
        )
        checks["runtime_staging_and_adversarial_paths"] = True

        crash_root = out_dir / "crash-runtime"
        crash_root.mkdir(mode=0o700)
        crash = run(
            [str(executable), "crash", str(crash_root)],
            env=os.environ.copy(),
        )
        check(
            crash.returncode == 77,
            "crash simulation did not terminate at the intended first-byte point",
        )
        crash_payload = json.loads(crash.stdout)
        ordinary = (
            Path(crash_payload["ordinaryCollision"]),
            Path(crash_payload["ordinaryHDR32"]),
            Path(crash_payload["ordinaryImage"]),
        )
        staged = Path(crash_payload["stagedCollision"])
        attempt = Path(crash_payload["attemptDirectory"])
        check(
            all(not os.path.lexists(path) for path in ordinary),
            "crash simulation exposed an ordinary output path",
        )
        check(
            staged.is_file()
            and staged.stat().st_size == 4096
            and attempt.is_dir()
            and staged.is_relative_to(attempt),
            "crash simulation did not retain its partial byte stream only in staging",
        )
        checks["forced_exit_first_byte_isolation"] = True

        source_hashes_after = {
            key: hashlib.sha256(
                path.read_text(encoding="utf-8").encode()
            ).hexdigest()
            for key, path in {
                "transaction": TRANSACTION_SWIFT,
                "resolvedConfig": RESOLVED_CONFIG_SWIFT,
                "appMain": APP_MAIN_SWIFT,
                "productPair": PRODUCT_PAIR_SWIFT,
                "resources": RESOURCES_SWIFT,
                "execution": EXECUTION_SWIFT,
                "traceCompletion": TRACE_COMPLETION_SWIFT,
                "composePhase": COMPOSE_PHASE_SWIFT,
                "outputs": OUTPUTS_SWIFT,
                "resourcePolicy": RESOURCE_POLICY_SWIFT,
                "traceCompletion": TRACE_COMPLETION_SWIFT,
                "composePhase": COMPOSE_PHASE_SWIFT,
                "composeFull": COMPOSE_SWIFTS[0],
                "composeHDR": COMPOSE_SWIFTS[1],
                "composeLegacy": COMPOSE_SWIFTS[2],
                "sourceList": SOURCE_LIST,
            }.items()
        }
        check(
            source_hashes_after == source_hashes_before,
            "production transaction sources changed during validation",
        )
        checks["production_sources_stable_during_run"] = True

        report = {
            "schema": "blackhole-scientific-output-transaction-validation-v1",
            "status": "PASS-SCOPED",
            "scope": (
                "first-byte private same-device staging, deterministic run "
                "binding, exclusive incomplete journal, and tested path/file "
                "identity failures"
            ),
            "notProven": [
                "power-loss durability of incomplete attempt directories",
                "cross-device rejection runtime fixture on a second writable volume",
                "same-uid adversary resistance during path-based renderer writes",
                "content-addressed sealing and final publication",
                "result signing and independent verification",
            ],
            "completionOpened": False,
            "scientificPromotionGranted": False,
            "checks": checks,
            "runtime": normal_payload,
            "mutationRejections": mutations,
            "forcedExit": {
                "returnCode": crash.returncode,
                "attemptDirectory": str(attempt),
                "stagedCollision": str(staged),
                "stagedBytes": staged.stat().st_size,
                "ordinaryPathsRemain": False,
            },
            "sourceSHA256": source_hashes_after,
        }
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
            "schema": "blackhole-scientific-output-transaction-validation-v1",
            "status": "FAIL",
            "completionOpened": False,
            "scientificPromotionGranted": False,
            "checks": checks,
            "details": details,
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
