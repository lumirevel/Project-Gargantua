#!/usr/bin/env python3
"""Exercise the production HDR32 + CollisionInfo64 tile completion path.

This is a scoped host-side regression. It compiles the real
``RenderTraceCompletion.swift`` against ABI-matched test fixtures, writes a
nontrivial tile into both retained primary artifacts, and verifies the exact
full-frame byte placement. It also mutation-checks the production planning,
width, metadata, and descriptor-retention guards.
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
TRACE = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Trace"
    / "RenderTraceCompletion.swift"
)
EXECUTION = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderExecution.swift"
)
POLICY = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderResourcePolicy.swift"
)
OUTPUTS = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Core"
    / "RenderOutputs.swift"
)
COMPOSE = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposePhase.swift"
)
COMPOSE_LEGACY = (
    ROOT
    / "Blackhole"
    / "Sources"
    / "Render"
    / "Compose"
    / "RenderComposeLegacyPhase.swift"
)


class ValidationError(RuntimeError):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_contract_errors(sources: dict[str, str]) -> list[str]:
    errors: list[str] = []
    required: dict[str, tuple[str, ...]] = {
        "trace": (
            "if input.useLinear32Intermediate {",
            "if !input.discardCollisionOutput,\n"
            "               let outHandle = input.outHandle {",
            "let rowBytes = tile.width * input.traceStride",
            "try outHandle.write(",
        ),
        "execution": (
            "!plan.flags.effectiveUseInMemoryCollisions &&\n"
            "            !plan.flags.effectiveDiscardCollisionOutput &&",
            "!plan.flags.effectiveUseLinear32Intermediate ||\n"
            "                config.scientificOutputTransaction != nil",
            "collisionInputHandle: outHandle",
            "linearInputHandle: linearOutHandle",
        ),
        "policy": (
            "!config.scientificAdmission.requested &&",
            "collisionLite32Safe =",
        ),
        "outputs": (
            'label: "collision64"',
            'label: "hdr32"',
            'label: "collisionMetadata"',
            'label: "hdr32Metadata"',
            'quarantine.records["collision64"]',
            "COLLISION64_SIZE_MISMATCH",
            "HDR32_SIZE_MISMATCH",
            "COLLISION64_ABI_OR_GEOMETRY_SIZE_MISMATCH",
            "HDR32_ABI_OR_GEOMETRY_SIZE_MISMATCH",
            "meta.collisionStride != MemoryLayout<CollisionInfo>.stride",
            "MemoryLayout<SIMD4<Float>>.stride",
        ),
        "compose": (
            "func stableComposeReadHandle(",
            "F_DUPFD_CLOEXEC",
            "collisionInputHandle: FileHandle?",
            "linearInputHandle: FileHandle?",
        ),
        "composeLegacy": ("try sampleHandle.seek(toOffset: 0)",),
    }
    for key, tokens in required.items():
        for token in tokens:
            if token not in sources[key]:
                errors.append(f"{key} missing {token!r}")
    return errors


def mutation_results(sources: dict[str, str]) -> dict[str, bool]:
    mutations = {
        "dual_write_removed": (
            "trace",
            "if !input.discardCollisionOutput,\n"
            "               let outHandle = input.outHandle {",
            "if false && !input.discardCollisionOutput,\n"
            "               let outHandle = input.outHandle {",
        ),
        "scientific_collision_handle_removed": (
            "execution",
            "config.scientificOutputTransaction != nil",
            "false",
        ),
        "collision64_width_guard_removed": (
            "policy",
            "!config.scientificAdmission.requested &&",
            "true &&",
        ),
        "collision_inventory_removed": (
            "outputs",
            'quarantine.records["collision64"]',
            'quarantine.records["collision64-removed"]',
        ),
        "independent_collision64_size_gate_removed": (
            "outputs",
            "COLLISION64_ABI_OR_GEOMETRY_SIZE_MISMATCH",
            "COLLISION64_DYNAMIC_EXPECTED_SIZE_ONLY",
        ),
        "retained_descriptor_removed": (
            "compose",
            "F_DUPFD_CLOEXEC",
            "-1",
        ),
        "legacy_shared_offset_reset_removed": (
            "composeLegacy",
            "try sampleHandle.seek(toOffset: 0)",
            "/* shared offset was not reset */",
        ),
    }
    results: dict[str, bool] = {}
    for label, (key, before, after) in mutations.items():
        check(before in sources[key], f"mutation anchor missing: {label}")
        candidate = dict(sources)
        candidate[key] = candidate[key].replace(before, after, 1)
        results[label] = bool(source_contract_errors(candidate))
    return results


HARNESS = r"""
import Foundation
import Metal

enum HarnessError: Error {
    case failed(String)
}

func require(_ value: @autoclosure () -> Bool, _ message: String) throws {
    if !value() { throw HarnessError.failed(message) }
}

enum RayTerminalStatus: UInt32 {
    case unset = 0
    case diskHit = 1
    case horizonCapture = 2
    case outerEscape = 3
    case invalidState = 4
    case stepLimit = 5
    case adaptiveRejectLimit = 6
}

struct CollisionInfo {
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
}

struct CollisionLite32 {
    var vDiskXYZ_T: SIMD4<Float>
    var noise_dirOct_hit: SIMD4<Float>
}

struct RenderTraceTile {
    let originX: Int
    let originY: Int
    let width: Int
    let height: Int
    let ordinal: Int
    var pixelCount: Int { width * height }
}

struct InFlightTraceSlot {
    let traceParamBuf: MTLBuffer
    let traceTileBuf: MTLBuffer?
    let linearParamBuf: MTLBuffer?
    let linearTileBuf: MTLBuffer?
}

struct RenderTracePhaseInput {
    let width: Int
    let totalPixels: Int
    let useLinear32Intermediate: Bool
    let useInMemoryCollisions: Bool
    let directLinearEnabled: Bool
    let collisionLite32Enabled: Bool
    let discardCollisionOutput: Bool
    let traceStride: Int
    let linearStride: Int
    let linearCloudBins: Int
    let collisionBase: UnsafeMutableRawPointer?
    let outHandle: FileHandle?
    let linearOutHandle: FileHandle?
}

func bytes<T>(_ values: [T]) -> Data {
    values.withUnsafeBytes { Data($0) }
}

func makeFile(_ path: String, size: UInt64) throws -> FileHandle {
    guard FileManager.default.createFile(atPath: path, contents: nil) else {
        throw HarnessError.failed("failed to create \(path)")
    }
    let handle = try FileHandle(forUpdating: URL(fileURLWithPath: path))
    try handle.truncate(atOffset: size)
    return handle
}

func expectedFrame<T>(
    values: [T],
    fullWidth: Int,
    fullHeight: Int,
    tile: RenderTraceTile
) -> Data {
    let stride = MemoryLayout<T>.stride
    var result = Data(
        repeating: 0,
        count: fullWidth * fullHeight * stride
    )
    let source = bytes(values)
    for row in 0..<tile.height {
        let count = tile.width * stride
        let sourceStart = row * count
        let destinationStart =
            ((tile.originY + row) * fullWidth + tile.originX) * stride
        result.replaceSubrange(
            destinationStart..<(destinationStart + count),
            with: source[sourceStart..<(sourceStart + count)]
        )
    }
    return result
}

do {
    try require(
        MemoryLayout<CollisionInfo>.stride == 64,
        "CollisionInfo fixture is not the production 64-byte ABI"
    )
    try require(
        MemoryLayout<CollisionLite32>.stride == 32,
        "CollisionLite32 fixture ABI mismatch"
    )
    guard let device = MTLCreateSystemDefaultDevice() else {
        throw HarnessError.failed("Metal device unavailable")
    }
    let width = 4
    let height = 3
    let tile = RenderTraceTile(
        originX: 1, originY: 1, width: 2, height: 2, ordinal: 0
    )
    let collisions = [
        CollisionInfo(
            hit: 1, ct: 1, T: 101, terminalStatus: 1,
            v_disk: SIMD4<Float>(1, 2, 3, 4),
            direct_world: SIMD4<Float>(5, 6, 7, 8),
            noise: 9, emit_r_norm: 10, emit_phi: 11, emit_z_norm: 12
        ),
        CollisionInfo(
            hit: 0, ct: 13, T: 0, terminalStatus: 2,
            v_disk: SIMD4<Float>(14, 15, 16, 17),
            direct_world: SIMD4<Float>(18, 19, 20, 21),
            noise: 22, emit_r_norm: 23, emit_phi: 24, emit_z_norm: 25
        ),
        CollisionInfo(
            hit: 1, ct: 26, T: 202, terminalStatus: 1,
            v_disk: SIMD4<Float>(27, 28, 29, 30),
            direct_world: SIMD4<Float>(31, 32, 33, 34),
            noise: 35, emit_r_norm: 36, emit_phi: 37, emit_z_norm: 38
        ),
        CollisionInfo(
            hit: 0, ct: 39, T: 0, terminalStatus: 3,
            v_disk: SIMD4<Float>(40, 41, 42, 43),
            direct_world: SIMD4<Float>(44, 45, 46, 47),
            noise: 48, emit_r_norm: 49, emit_phi: 50, emit_z_norm: 51
        ),
    ]
    let radiance = [
        SIMD4<Float>(0.1, 0.2, 0.3, 0.10),
        SIMD4<Float>(1.1, 1.2, 1.3, 0.20),
        SIMD4<Float>(2.1, 2.2, 2.3, 0.30),
        SIMD4<Float>(3.1, 3.2, 3.3, 0.40),
    ]
    guard
        let traceParam = device.makeBuffer(length: 16, options: .storageModeShared),
        let traceTile = device.makeBuffer(
            bytes: collisions,
            length: collisions.count * MemoryLayout<CollisionInfo>.stride,
            options: .storageModeShared
        ),
        let linearTile = device.makeBuffer(
            bytes: radiance,
            length: radiance.count * MemoryLayout<SIMD4<Float>>.stride,
            options: .storageModeShared
        )
    else {
        throw HarnessError.failed("failed to allocate Metal fixture buffers")
    }

    let root = CommandLine.arguments[1]
    let collisionPath = root + "/collision64.bin"
    let hdrPath = root + "/radiance.hdr32"
    let collisionBytes =
        width * height * MemoryLayout<CollisionInfo>.stride
    let hdrBytes = width * height * MemoryLayout<SIMD4<Float>>.stride
    let collisionHandle = try makeFile(
        collisionPath, size: UInt64(collisionBytes)
    )
    let hdrHandle = try makeFile(hdrPath, size: UInt64(hdrBytes))
    let slot = InFlightTraceSlot(
        traceParamBuf: traceParam,
        traceTileBuf: traceTile,
        linearParamBuf: nil,
        linearTileBuf: linearTile
    )
    let input = RenderTracePhaseInput(
        width: width,
        totalPixels: width * height,
        useLinear32Intermediate: true,
        useInMemoryCollisions: false,
        directLinearEnabled: false,
        collisionLite32Enabled: false,
        discardCollisionOutput: false,
        traceStride: MemoryLayout<CollisionInfo>.stride,
        linearStride: MemoryLayout<SIMD4<Float>>.stride,
        linearCloudBins: 16,
        collisionBase: nil,
        outHandle: collisionHandle,
        linearOutHandle: hdrHandle
    )
    let result = try RenderTraceCompletion.processTile(
        input: input, slot: slot, tile: tile
    )
    try collisionHandle.synchronize()
    try hdrHandle.synchronize()
    try collisionHandle.close()
    try hdrHandle.close()

    let observedCollision = try Data(
        contentsOf: URL(fileURLWithPath: collisionPath)
    )
    let observedHDR = try Data(
        contentsOf: URL(fileURLWithPath: hdrPath)
    )
    let expectedCollision = expectedFrame(
        values: collisions,
        fullWidth: width,
        fullHeight: height,
        tile: tile
    )
    let expectedHDR = expectedFrame(
        values: radiance,
        fullWidth: width,
        fullHeight: height,
        tile: tile
    )
    try require(
        observedCollision == expectedCollision,
        "collision64 tile bytes were not placed exactly"
    )
    try require(
        observedHDR == expectedHDR,
        "HDR32 tile bytes were not placed exactly"
    )
    try require(result.localHits == 2, "hit accounting mismatch")
    try require(
        result.terminalCounts[1] == 2
            && result.terminalCounts[2] == 1
            && result.terminalCounts[3] == 1
            && result.terminalConsistencyFailures == 0,
        "terminal accounting mismatch"
    )
    try require(
        result.linearCloudSampleCount == 4,
        "HDR cloud accounting mismatch"
    )

    let payload: [String: Any] = [
        "status": "PASS",
        "collisionStrideBytes": MemoryLayout<CollisionInfo>.stride,
        "hdrStrideBytes": MemoryLayout<SIMD4<Float>>.stride,
        "collisionBytes": observedCollision.count,
        "hdrBytes": observedHDR.count,
        "localHits": result.localHits,
        "terminalDiskHit": result.terminalCounts[1],
        "terminalCapture": result.terminalCounts[2],
        "terminalEscape": result.terminalCounts[3],
        "terminalConsistencyFailures": result.terminalConsistencyFailures,
        "linearCloudSampleCount": result.linearCloudSampleCount,
    ]
    let data = try JSONSerialization.data(
        withJSONObject: payload, options: [.prettyPrinted, .sortedKeys]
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
            "BH_SCIENTIFIC_DUAL_ARTIFACT_OUT",
            "/private/tmp/bh_scientific_dual_artifact_provenance",
        )
    )
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, mode=0o700)
    os.chmod(out_dir, 0o700)
    report_path = out_dir / "scientific_dual_artifact_validation.json"
    source_paths = {
        "trace": TRACE,
        "execution": EXECUTION,
        "policy": POLICY,
        "outputs": OUTPUTS,
        "compose": COMPOSE,
        "composeLegacy": COMPOSE_LEGACY,
    }
    sources = {
        key: path.read_text(encoding="utf-8")
        for key, path in source_paths.items()
    }
    hashes_before = {key: sha256(path) for key, path in source_paths.items()}
    try:
        errors = source_contract_errors(sources)
        check(not errors, "; ".join(errors))
        mutations = mutation_results(sources)
        check(all(mutations.values()), "a production mutation escaped detection")

        harness = out_dir / "main.swift"
        harness.write_text(HARNESS, encoding="utf-8")
        executable = out_dir / "dual_artifact_harness"
        prefix, environment = swift_compile_prefix()
        compiled = subprocess.run(
            [
                *prefix,
                str(TRACE),
                str(harness),
                "-framework",
                "Metal",
                "-o",
                str(executable),
            ],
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
            "production completion harness compile failed:\n" + compiled.stderr,
        )
        runtime = subprocess.run(
            [str(executable), str(out_dir)],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=60,
        )
        check(
            runtime.returncode == 0,
            "production completion harness failed:\n"
            + runtime.stdout
            + runtime.stderr,
        )
        runtime_payload = json.loads(runtime.stdout)
        check(runtime_payload.get("status") == "PASS", "runtime did not pass")
        hashes_after = {key: sha256(path) for key, path in source_paths.items()}
        check(
            hashes_after == hashes_before,
            "production sources changed during validation",
        )
        collision = out_dir / "collision64.bin"
        hdr = out_dir / "radiance.hdr32"
        report: dict[str, Any] = {
            "schema":
                "blackhole-scientific-dual-artifact-validation-v1",
            "status": "PASS-SCOPED",
            "scope":
                "production tile completion exact-byte dual write and "
                "static cross-layer scientific artifact guards",
            "scientificPromotionGranted": False,
            "checks": {
                "crossLayerSourceContract": True,
                "mutationRejections": all(mutations.values()),
                "productionSwiftCompiled": True,
                "exactCollision64TilePlacement": True,
                "exactHDR32TilePlacement": True,
                "terminalLedgerFromCollision64": True,
                "productionSourcesStable": True,
            },
            "mutationRejections": mutations,
            "runtime": runtime_payload,
            "artifactSHA256": {
                "collision64": sha256(collision),
                "hdr32": sha256(hdr),
            },
            "sourceSHA256": hashes_after,
            "notProven": [
                "full admission-to-render transaction execution",
                "power-loss durability",
                "content-addressed final publication",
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
                "blackhole-scientific-dual-artifact-validation-v1",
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
