#!/usr/bin/env python3
"""Validate persisted CollisionInfo64/HDR32 semantic admission gates.

This scoped validator compiles the exact scanner slice from RenderOutputs.swift,
exercises valid and adversarial binary payloads, and separately compiles the
production ScientificOutputTransaction descriptor-sealing API. It never grants
scientific completion or publication.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from swift_toolchain import swift_compile_prefix


ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderOutputs.swift"
)
TRANSACTION = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "ScientificOutputTransaction.swift"
)
BEGIN_MARKER = "// SCIENTIFIC_PERSISTED_ARTIFACT_SCANNER_BEGIN"
END_MARKER = "// SCIENTIFIC_PERSISTED_ARTIFACT_SCANNER_END"


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scanner_slice(source: str) -> str:
    start = source.find(BEGIN_MARKER)
    end = source.find(END_MARKER)
    check(start >= 0 and end > start, "production scanner markers are missing")
    return source[start + len(BEGIN_MARKER) : end]


def source_contract_errors(outputs: str, transaction: str) -> list[str]:
    errors: list[str] = []
    output_tokens = (
        "ScientificPersistedArtifactScanner",
        "Darwin.pread(",
        "switch record.hit",
        "guard record.terminalStatus <",
        "terminalCounts != expectedTerminalCounts",
        "COLLISION64_HIT_ENCODING_INVALID",
        "COLLISION64_TERMINAL_STATUS_INVALID",
        "COLLISION64_TERMINAL_HIT_SEMANTICS_INVALID",
        "COLLISION64_TERMINAL_LEDGER_MISMATCH",
        "COLLISION64_DESCRIPTOR_DIGEST_MISMATCH",
        "pixel.x.isFinite && pixel.y.isFinite",
        "pixel.x < 0 || pixel.y < 0 || pixel.z < 0",
        "pixel.w != expectedAuxiliary",
        "HDR32_NONFINITE_COMPONENT",
        "HDR32_NEGATIVE_RADIANCE",
        "HDR32_AUXILIARY_CHANNEL_SEMANTICS_INVALID",
        "HDR32_BACKGROUND_RADIANCE_NONZERO",
        "HDR32_DESCRIPTOR_DIGEST_MISMATCH",
        "HDR32_COLLISION_COHERENCE_UNAVAILABLE",
        ".withSealedPrimaryArtifactReadDescriptor(",
        "collisionHitMask:\n"
        "                                            collisionSemanticScan?.hitMask",
        "persistedArtifactSemanticValidation: semanticValidation",
        'schema: "blackhole-scientific-render-result-v2"',
        "aliasesPublished: false",
        "resultSigned: false",
        "fullRendererPromotion: false",
        "wholeRendererPromotionAllowed: false",
    )
    transaction_tokens = (
        "retainedPrimaryHandlesByExecutionPath",
        "func withSealedPrimaryArtifactReadDescriptor<T>(",
        "F_DUPFD_CLOEXEC",
        "let result = try body(duplicateDescriptor)",
        "scientific primary artifact changed during semantic scan",
        "try? retained.close()",
        "retainedPrimaryHandlesByExecutionPath.removeValue(",
    )
    for token in output_tokens:
        if token not in outputs:
            errors.append(f"RenderOutputs missing {token!r}")
    for token in transaction_tokens:
        if token not in transaction:
            errors.append(f"transaction missing {token!r}")
    if outputs.count(".withSealedPrimaryArtifactReadDescriptor(") != 2:
        errors.append(
            "RenderOutputs must seal-scan both collision64 and HDR32"
        )
    return errors


def mutation_results(outputs: str, transaction: str) -> dict[str, bool]:
    mutations = {
        "collision_hit_gate_removed": (
            "outputs",
            "COLLISION64_HIT_ENCODING_INVALID",
            "COLLISION64_HIT_ENCODING_IGNORED",
        ),
        "collision_status_gate_removed": (
            "outputs",
            "COLLISION64_TERMINAL_STATUS_INVALID",
            "COLLISION64_TERMINAL_STATUS_IGNORED",
        ),
        "collision_semantics_gate_removed": (
            "outputs",
            "COLLISION64_TERMINAL_HIT_SEMANTICS_INVALID",
            "COLLISION64_TERMINAL_HIT_SEMANTICS_IGNORED",
        ),
        "collision_ledger_compare_removed": (
            "outputs",
            "terminalCounts != expectedTerminalCounts",
            "false",
        ),
        "collision_digest_gate_removed": (
            "outputs",
            "COLLISION64_DESCRIPTOR_DIGEST_MISMATCH",
            "COLLISION64_DESCRIPTOR_DIGEST_IGNORED",
        ),
        "hdr_finite_gate_removed": (
            "outputs",
            "HDR32_NONFINITE_COMPONENT",
            "HDR32_BAD_COMPONENT_IGNORED",
        ),
        "hdr_negative_gate_removed": (
            "outputs",
            "HDR32_NEGATIVE_RADIANCE",
            "HDR32_SIGN_IGNORED",
        ),
        "hdr_aux_gate_removed": (
            "outputs",
            "HDR32_AUXILIARY_CHANNEL_SEMANTICS_INVALID",
            "HDR32_AUXILIARY_CHANNEL_IGNORED",
        ),
        "hdr_background_gate_removed": (
            "outputs",
            "HDR32_BACKGROUND_RADIANCE_NONZERO",
            "HDR32_BACKGROUND_RADIANCE_IGNORED",
        ),
        "hdr_digest_gate_removed": (
            "outputs",
            "HDR32_DESCRIPTOR_DIGEST_MISMATCH",
            "HDR32_DESCRIPTOR_DIGEST_IGNORED",
        ),
        "descriptor_scan_call_removed": (
            "outputs",
            ".withSealedPrimaryArtifactReadDescriptor(",
            ".withMutablePathArtifactRead(",
        ),
        "descriptor_cloexec_removed": (
            "transaction",
            "F_DUPFD_CLOEXEC",
            "F_DUPFD",
        ),
        "descriptor_seal_removed": (
            "transaction",
            "try? retained.close()",
            "/* writable alias left open */",
        ),
    }
    results: dict[str, bool] = {}
    for label, (target, before, after) in mutations.items():
        source = outputs if target == "outputs" else transaction
        check(before in source, f"mutation anchor missing: {label}")
        candidate_outputs = outputs
        candidate_transaction = transaction
        if target == "outputs":
            replace_count = -1 if label == "descriptor_scan_call_removed" else 1
            candidate_outputs = outputs.replace(
                before, after, replace_count
            )
        else:
            candidate_transaction = transaction.replace(before, after, 1)
        results[label] = bool(
            source_contract_errors(
                candidate_outputs,
                candidate_transaction,
            )
        )
    return results


def scanner_harness(scanner: str) -> str:
    return f"""
import Foundation
import CryptoKit
import Darwin

struct CollisionInfo {{
    var hit: UInt32
    var ct: Float
    var T: Float
    var terminalStatus: UInt32
    var v_disk: SIMD4<Float>
    var direct_world: SIMD4<Float>
    var noise: Float
    var emit_r_norm: Float
    var emit_phi: Float
    var emit_z_norm: Float
}}

enum RayTerminalStatus: UInt32 {{
    case unset = 0
    case diskHit = 1
    case horizonCapture = 2
    case outerEscape = 3
    case invalidState = 4
    case stepLimit = 5
    case adaptiveRejectLimit = 6
}}

{scanner}

enum HarnessError: Error {{ case failed(String) }}

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {{
    if !condition() {{ throw HarnessError.failed(message) }}
}}

func bytes<T>(_ values: [T]) -> Data {{
    values.withUnsafeBytes {{ Data($0) }}
}}

func digest(_ data: Data) -> String {{
    SHA256.hash(data: data).map {{ String(format: "%02x", $0) }}.joined()
}}

func writeAndOpen(_ data: Data, _ path: String) throws -> Int32 {{
    try data.write(to: URL(fileURLWithPath: path))
    let descriptor = path.withCString {{ open($0, O_RDONLY | O_CLOEXEC) }}
    try require(descriptor >= 0, "failed to open fixture")
    return descriptor
}}

private func collisionScan(
    _ values: [CollisionInfo],
    expectedCounts: [String: UInt64]? = nil,
    expectedDigest: String? = nil,
    path: String
) throws -> ScientificCollisionSemanticScanV1 {{
    let data = bytes(values)
    let descriptor = try writeAndOpen(data, path)
    defer {{ close(descriptor) }}
    let counts = expectedCounts ?? [
        "unset": 0, "diskHit": 2, "horizonCapture": 1,
        "outerEscape": 1, "invalidState": 0, "stepLimit": 0,
        "adaptiveRejectLimit": 0,
    ]
    return try ScientificPersistedArtifactScanner.scanCollision64(
        descriptor: descriptor,
        pixelCount: values.count,
        expectedSHA256: expectedDigest ?? digest(data),
        expectedTerminalCounts: counts
    )
}}

private func hdrScan(
    _ values: [SIMD4<Float>],
    hitMask: [UInt8],
    expectedDigest: String? = nil,
    path: String
) throws -> ScientificHDR32SemanticScanV1 {{
    let data = bytes(values)
    let descriptor = try writeAndOpen(data, path)
    defer {{ close(descriptor) }}
    return try ScientificPersistedArtifactScanner.scanHDR32(
        descriptor: descriptor,
        pixelCount: values.count,
        collisionHitMask: hitMask,
        expectedSHA256: expectedDigest ?? digest(data)
    )
}}

private func run() throws {{
let root = CommandLine.arguments[1]
let collisionPath = root + "/collision64.bin"
let hdrPath = root + "/radiance.hdr32"
let goodCollision = [
    CollisionInfo(hit: 1, ct: 1, T: 100, terminalStatus: 1,
        v_disk: SIMD4<Float>(1, 2, 3, 4),
        direct_world: SIMD4<Float>(5, 6, 7, 8),
        noise: 0, emit_r_norm: 0.1, emit_phi: 0.2, emit_z_norm: 0.3),
    CollisionInfo(hit: 0, ct: 2, T: 0, terminalStatus: 2,
        v_disk: .zero, direct_world: .zero, noise: 0,
        emit_r_norm: 0, emit_phi: 0, emit_z_norm: 0),
    CollisionInfo(hit: 0, ct: 3, T: 0, terminalStatus: 3,
        v_disk: .zero, direct_world: .zero, noise: 0,
        emit_r_norm: 0, emit_phi: 0, emit_z_norm: 0),
    CollisionInfo(hit: 1, ct: 4, T: 200, terminalStatus: 1,
        v_disk: SIMD4<Float>(9, 10, 11, 12),
        direct_world: SIMD4<Float>(13, 14, 15, 16),
        noise: 0, emit_r_norm: 0.4, emit_phi: 0.5, emit_z_norm: 0.6),
]
let goodHDR = [
    SIMD4<Float>(1, 2, 3, 2),
    SIMD4<Float>(0, 0, 0, -2),
    SIMD4<Float>(0, 0, 0, -2),
    SIMD4<Float>(4, 5, 6, 2),
]

let collisionGood = try collisionScan(goodCollision, path: collisionPath)
try require(collisionGood.blockers.isEmpty, "valid collision was blocked")
try require(collisionGood.hitCount == 2, "valid hit count changed")
let hdrGood = try hdrScan(
    goodHDR, hitMask: collisionGood.hitMask, path: hdrPath
)
try require(hdrGood.blockers.isEmpty, "valid HDR32 was blocked")
try require(hdrGood.finitePixelCount == 4, "finite pixel count changed")

var badStatus = goodCollision
badStatus[0].terminalStatus = 99
let statusResult = try collisionScan(badStatus, path: collisionPath)
try require(
    statusResult.blockers.contains("COLLISION64_TERMINAL_STATUS_INVALID"),
    "unknown terminal status was accepted"
)

var badHitEncoding = goodCollision
badHitEncoding[0].hit = 2
let hitEncodingResult = try collisionScan(
    badHitEncoding, path: collisionPath
)
try require(
    hitEncodingResult.blockers.contains("COLLISION64_HIT_ENCODING_INVALID"),
    "non-binary hit was accepted"
)

var badSemantics = goodCollision
badSemantics[0].hit = 0
let semanticsResult = try collisionScan(badSemantics, path: collisionPath)
try require(
    semanticsResult.blockers.contains(
        "COLLISION64_TERMINAL_HIT_SEMANTICS_INVALID"
    ),
    "diskHit without hit was accepted"
)

var badLedger = [
    "unset": UInt64(0), "diskHit": UInt64(1),
    "horizonCapture": UInt64(1), "outerEscape": UInt64(2),
    "invalidState": UInt64(0), "stepLimit": UInt64(0),
    "adaptiveRejectLimit": UInt64(0),
]
let ledgerResult = try collisionScan(
    goodCollision, expectedCounts: badLedger, path: collisionPath
)
try require(
    ledgerResult.blockers.contains("COLLISION64_TERMINAL_LEDGER_MISMATCH"),
    "persisted/host terminal mismatch was accepted"
)
let collisionDigestResult = try collisionScan(
    goodCollision, expectedDigest: String(repeating: "0", count: 64),
    path: collisionPath
)
try require(
    collisionDigestResult.blockers.contains(
        "COLLISION64_DESCRIPTOR_DIGEST_MISMATCH"
    ),
    "collision descriptor digest mismatch was accepted"
)

var nonfinite = goodHDR
nonfinite[0].x = .nan
let nonfiniteResult = try hdrScan(
    nonfinite, hitMask: collisionGood.hitMask, path: hdrPath
)
try require(
    nonfiniteResult.blockers.contains("HDR32_NONFINITE_COMPONENT"),
    "nonfinite HDR component was accepted"
)

var negative = goodHDR
negative[0].y = -1
let negativeResult = try hdrScan(
    negative, hitMask: collisionGood.hitMask, path: hdrPath
)
try require(
    negativeResult.blockers.contains("HDR32_NEGATIVE_RADIANCE"),
    "negative radiance was accepted"
)

var badAux = goodHDR
badAux[0].w = -2
let auxResult = try hdrScan(
    badAux, hitMask: collisionGood.hitMask, path: hdrPath
)
try require(
    auxResult.blockers.contains(
        "HDR32_AUXILIARY_CHANNEL_SEMANTICS_INVALID"
    ),
    "HDR hit/background sentinel mismatch was accepted"
)

var badBackground = goodHDR
badBackground[1].x = 0.01
let backgroundResult = try hdrScan(
    badBackground, hitMask: collisionGood.hitMask, path: hdrPath
)
try require(
    backgroundResult.blockers.contains("HDR32_BACKGROUND_RADIANCE_NONZERO"),
    "background-off radiance was accepted"
)

let hdrDigestResult = try hdrScan(
    goodHDR, hitMask: collisionGood.hitMask,
    expectedDigest: String(repeating: "f", count: 64), path: hdrPath
)
try require(
    hdrDigestResult.blockers.contains("HDR32_DESCRIPTOR_DIGEST_MISMATCH"),
    "HDR descriptor digest mismatch was accepted"
)

let noCoherenceData = bytes(goodHDR)
let noCoherenceDescriptor = try writeAndOpen(noCoherenceData, hdrPath)
defer {{ close(noCoherenceDescriptor) }}
let noCoherence = try ScientificPersistedArtifactScanner.scanHDR32(
    descriptor: noCoherenceDescriptor,
    pixelCount: goodHDR.count,
    collisionHitMask: nil,
    expectedSHA256: digest(noCoherenceData)
)
try require(
    noCoherence.blockers.contains("HDR32_COLLISION_COHERENCE_UNAVAILABLE"),
    "HDR scan without collision authority was accepted"
)

print([
    "status": "PASS",
    "collisionRecords": collisionGood.recordCount,
    "collisionHits": collisionGood.hitCount,
    "hdrPixels": hdrGood.pixelCount,
    "hdrFinitePixels": hdrGood.finitePixelCount,
    "runtimeAdversarialCases": 10,
] as [String: Any])
}}

try run()
"""


def transaction_harness() -> str:
    return r"""
import Foundation
import Darwin

enum HarnessError: Error { case failed(String) }

func require(_ condition: @autoclosure () -> Bool, _ message: String) throws {
    if !condition() { throw HarnessError.failed(message) }
}

let root = CommandLine.arguments[1]
try FileManager.default.createDirectory(
    atPath: root, withIntermediateDirectories: true
)
let paths = ScientificRequestedOutputPaths(
    collision64: root + "/collision.bin",
    hdr32: root + "/radiance.hdr32",
    image: root + "/image.png"
)
let binding = ScientificRunBindingV1(
    schema: ScientificOutputTransaction.runBindingSchema,
    claimProfile: "semantic-scan-test",
    scopedAllowedClaim: "descriptor-seal-test-only",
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
let transaction = try ScientificOutputTransaction.begin(
    requestedPaths: paths, runBinding: binding
)
let handle = try transaction.openPrimaryArtifactExclusive(
    executionPath: transaction.executionPaths.collision64,
    expectedBytes: 4
)
try handle.write(contentsOf: Data([1, 2, 3, 4]))
try handle.synchronize()
let originalDescriptor = handle.fileDescriptor
let observed = try transaction.withSealedPrimaryArtifactReadDescriptor(
    executionPath: transaction.executionPaths.collision64,
    expectedBytes: 4
) { descriptor in
    try require(
        descriptor != originalDescriptor,
        "semantic callback did not receive a duplicate descriptor"
    )
    let flags = fcntl(descriptor, F_GETFD)
    try require(
        flags >= 0 && (flags & FD_CLOEXEC) != 0,
        "semantic descriptor is inheritable"
    )
    var data = [UInt8](repeating: 0, count: 4)
    let count = data.withUnsafeMutableBytes {
        pread(descriptor, $0.baseAddress, $0.count, 0)
    }
    try require(count == 4, "semantic descriptor pread failed")
    return Data(data)
}
try require(observed == Data([1, 2, 3, 4]), "sealed bytes changed")
errno = 0
try require(
    fcntl(originalDescriptor, F_GETFD) == -1 && errno == EBADF,
    "renderer-facing writable descriptor remained open after semantic scan"
)
do {
    _ = try transaction.withSealedPrimaryArtifactReadDescriptor(
        executionPath: transaction.executionPaths.collision64,
        expectedBytes: 4
    ) { _ in true }
    throw HarnessError.failed("second semantic scan unexpectedly succeeded")
} catch let error as HarnessError {
    throw error
} catch {
    // Expected: the exact writable authority was consumed by the first scan.
}
let journal = try transaction.closeIncompleteAfterFailure(
    HarnessError.failed("intentional scoped closure")
)
try require(
    FileManager.default.fileExists(atPath: journal),
    "terminal incomplete journal was not committed"
)
print([
    "status": "PASS",
    "sealedBytes": observed.count,
    "cloexec": true,
    "writableAliasClosed": true,
] as [String: Any])
"""


def compile_and_run(
    sources: list[Path],
    output: Path,
    arguments: list[str],
    frameworks: tuple[str, ...] = (),
) -> dict[str, Any]:
    prefix, environment = swift_compile_prefix()
    command = [*prefix, *map(str, sources)]
    for framework in frameworks:
        command.extend(["-framework", framework])
    command.extend(["-o", str(output)])
    compiled = subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=180,
    )
    check(
        compiled.returncode == 0,
        "Swift harness compile failed:\n" + compiled.stderr,
    )
    runtime = subprocess.run(
        [str(output), *arguments],
        cwd=ROOT,
        env=environment,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
        timeout=60,
    )
    check(
        runtime.returncode == 0,
        "Swift harness failed:\n" + runtime.stdout + runtime.stderr,
    )
    return {
        "stdout": runtime.stdout.strip(),
        "stderr": runtime.stderr.strip(),
    }


def main() -> int:
    out_dir = Path(
        os.environ.get(
            "BH_SCIENTIFIC_SEMANTIC_VALIDATION_OUT",
            "/private/tmp/bh_scientific_artifact_semantics",
        )
    ).resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    report_path = out_dir / "scientific_artifact_semantics_validation.json"
    try:
        outputs_source = OUTPUTS.read_text(encoding="utf-8")
        transaction_source = TRANSACTION.read_text(encoding="utf-8")
        hashes_before = {
            "RenderOutputs.swift": sha256(OUTPUTS),
            "ScientificOutputTransaction.swift": sha256(TRANSACTION),
        }
        errors = source_contract_errors(outputs_source, transaction_source)
        check(not errors, "; ".join(errors))
        mutations = mutation_results(outputs_source, transaction_source)
        check(all(mutations.values()), "one or more source mutations survived")

        scanner_swift = out_dir / "ScannerHarness.swift"
        scanner_swift.write_text(
            scanner_harness(scanner_slice(outputs_source)),
            encoding="utf-8",
        )
        scanner_runtime = compile_and_run(
            [scanner_swift],
            out_dir / "scanner_harness",
            [str(out_dir)],
        )

        transaction_harness_dir = out_dir / "transaction_harness_source"
        transaction_harness_dir.mkdir()
        transaction_swift = transaction_harness_dir / "main.swift"
        transaction_swift.write_text(
            transaction_harness(),
            encoding="utf-8",
        )
        transaction_runtime = compile_and_run(
            [TRANSACTION, transaction_swift],
            out_dir / "transaction_harness",
            [str(out_dir / "transaction")],
            frameworks=("Security",),
        )
        hashes_after = {
            "RenderOutputs.swift": sha256(OUTPUTS),
            "ScientificOutputTransaction.swift": sha256(TRANSACTION),
        }
        check(
            hashes_after == hashes_before,
            "production sources changed during validation",
        )
        report: dict[str, Any] = {
            "schema":
                "blackhole-scientific-artifact-semantics-validation-v1",
            "status": "PASS-SCOPED",
            "scientificPromotionGranted": False,
            "scope":
                "persisted CollisionInfo64 terminal/hit/ledger semantics, "
                "HDR32 finite/radiance/channel semantics, and retained "
                "descriptor sealing",
            "checks": {
                "productionSourceContract": True,
                "allSourceMutationsRejected": True,
                "exactProductionScannerSliceCompiled": True,
                "runtimeAdversarialPayloadsRejected": True,
                "retainedDescriptorRead": True,
                "descriptorCLOEXEC": True,
                "writableAliasClosedAfterScan": True,
                "productionSourcesStable": True,
            },
            "mutationRejections": mutations,
            "scannerRuntime": scanner_runtime,
            "transactionRuntime": transaction_runtime,
            "sourceSHA256": hashes_after,
            "notProven": [
                "full admitted GPU render execution",
                "power-loss durability",
                "content-addressed publication",
                "result signing or independent verification",
            ],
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
        report = {
            "schema":
                "blackhole-scientific-artifact-semantics-validation-v1",
            "status": "FAIL",
            "scientificPromotionGranted": False,
            "error": str(error),
        }
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, indent=2, sort_keys=True))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
