import Foundation
import Metal

struct RenderTraceCompletionResult {
    let localHits: Int
    let terminalCounts: [UInt32]
    let terminalConsistencyFailures: UInt32
    let linearCloudHist: [UInt32]
    let linearCloudSampleCount: UInt64
}

enum RenderTraceCompletion {
    private static let terminalCount = Int(RayTerminalStatus.adaptiveRejectLimit.rawValue) + 1

    private static func recordTerminal(
        status rawStatus: UInt32,
        hit: Bool,
        counts: inout [UInt32],
        consistencyFailures: inout UInt32
    ) {
        let maxStatus = RayTerminalStatus.adaptiveRejectLimit.rawValue
        let status: UInt32
        if rawStatus <= maxStatus {
            status = rawStatus
        } else {
            // Unknown ABI values are numerical failures, never background.
            status = RayTerminalStatus.invalidState.rawValue
            consistencyFailures &+= 1
        }
        counts[Int(status)] &+= 1

        let consistent: Bool
        switch status {
        case RayTerminalStatus.diskHit.rawValue:
            consistent = hit
        case RayTerminalStatus.horizonCapture.rawValue,
             RayTerminalStatus.outerEscape.rawValue:
            // Volume transport may retain a radiative contribution (`hit`)
            // while preserving its physical radial terminal class.
            consistent = true
        default:
            // Unset/numerical/budget terminals have no authority to commit a
            // plausible radiative hit.
            consistent = !hit
        }
        if !consistent { consistencyFailures &+= 1 }
    }


    static func processTile(
        input: RenderTracePhaseInput,
        slot: InFlightTraceSlot,
        tile: RenderTraceTile
    ) throws -> RenderTraceCompletionResult {
        var localHits = 0
        var terminalCounts = [UInt32](repeating: 0, count: terminalCount)
        var terminalConsistencyFailures: UInt32 = 0
        var linearCloudHist = [UInt32](repeating: 0, count: input.linearCloudBins)
        var linearCloudSampleCount: UInt64 = 0

        if input.directLinearEnabled {
            // Pixel hits and every primary/subray terminal are accumulated by
            // the direct-linear GPU kernel.
        } else if input.useInMemoryCollisions {
            if let collisionBase = input.collisionBase {
                let fullPtr = collisionBase.bindMemory(to: CollisionInfo.self, capacity: input.totalPixels)
                for row in 0..<tile.height {
                    let rowBase = (tile.originY + row) * input.width + tile.originX
                    for col in 0..<tile.width {
                        let record = fullPtr[rowBase + col]
                        let hit = record.hit != 0
                        if hit { localHits += 1 }
                        recordTerminal(
                            status: record.terminalStatus,
                            hit: hit,
                            counts: &terminalCounts,
                            consistencyFailures: &terminalConsistencyFailures
                        )
                    }
                }
            }
        } else if let traceTileBuf = slot.traceTileBuf {
            let ptr = traceTileBuf.contents().bindMemory(to: CollisionInfo.self, capacity: tile.pixelCount)
            for i in 0..<tile.pixelCount {
                let record = ptr[i]
                let hit = record.hit != 0
                if hit { localHits += 1 }
                recordTerminal(
                    status: record.terminalStatus,
                    hit: hit,
                    counts: &terminalCounts,
                    consistencyFailures: &terminalConsistencyFailures
                )
            }
        }

        if input.useLinear32Intermediate {
            guard let linearOutHandle = input.linearOutHandle, let linearTileBuf = slot.linearTileBuf else {
                throw NSError(domain: "Blackhole", code: 71, userInfo: [NSLocalizedDescriptionKey: "linear32 output buffers missing"])
            }
            let linearPtr = linearTileBuf.contents().bindMemory(to: SIMD4<Float>.self, capacity: tile.pixelCount)
            for i in 0..<tile.pixelCount {
                let w = linearPtr[i].w
                if w < 0 { continue }
                let cloud = min(max(Double(w), 0.0), 1.0)
                let bin = min(max(Int(floor(cloud * Double(input.linearCloudBins - 1) + 0.5)), 0), input.linearCloudBins - 1)
                linearCloudHist[bin] = linearCloudHist[bin] &+ 1
                linearCloudSampleCount += 1
            }
            for row in 0..<tile.height {
                let rowBytes = tile.width * input.linearStride
                let src = linearTileBuf.contents().advanced(by: row * rowBytes)
                let dstOffset = ((tile.originY + row) * input.width + tile.originX) * input.linearStride
                try linearOutHandle.seek(toOffset: UInt64(dstOffset))
                try linearOutHandle.write(contentsOf: Data(bytes: src, count: rowBytes))
            }
            if !input.discardCollisionOutput,
               let outHandle = input.outHandle {
                guard let traceTileBuf = slot.traceTileBuf else {
                    throw NSError(
                        domain: "Blackhole",
                        code: 73,
                        userInfo: [
                            NSLocalizedDescriptionKey:
                                "linear32 scientific provenance path is " +
                                "missing its collision trace buffer",
                        ]
                    )
                }
                for row in 0..<tile.height {
                    let rowBytes = tile.width * input.traceStride
                    let src = traceTileBuf.contents().advanced(
                        by: row * rowBytes
                    )
                    let dstOffset =
                        ((tile.originY + row) * input.width +
                            tile.originX) * input.traceStride
                    try outHandle.seek(toOffset: UInt64(dstOffset))
                    try outHandle.write(
                        contentsOf: Data(bytes: src, count: rowBytes)
                    )
                }
            }
        } else if !input.useInMemoryCollisions {
            if let traceTileBuf = slot.traceTileBuf {
                for row in 0..<tile.height {
                    let rowBytes = tile.width * input.traceStride
                    let src = traceTileBuf.contents().advanced(by: row * rowBytes)
                    let dstOffset = ((tile.originY + row) * input.width + tile.originX) * input.traceStride
                    if let outHandle = input.outHandle {
                        try outHandle.seek(toOffset: UInt64(dstOffset))
                        try outHandle.write(contentsOf: Data(bytes: src, count: rowBytes))
                    } else if input.discardCollisionOutput {
                        // intentionally skip collision writes when output is marked disposable
                    } else {
                        throw NSError(domain: "Blackhole", code: 72, userInfo: [NSLocalizedDescriptionKey: "no collision output sink available"])
                    }
                }
            }
        }

        return RenderTraceCompletionResult(
            localHits: localHits,
            terminalCounts: terminalCounts,
            terminalConsistencyFailures: terminalConsistencyFailures,
            linearCloudHist: linearCloudHist,
            linearCloudSampleCount: linearCloudSampleCount
        )
    }
}
