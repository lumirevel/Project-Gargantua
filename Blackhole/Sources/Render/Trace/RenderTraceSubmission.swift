import Foundation
import Metal

enum RenderTraceSubmission {
    // Diagnostic: BH_GPU_TIMING=1 prints each trace command buffer's GPU time.
    static let gpuTimingEnabled = ProcessInfo.processInfo.environment["BH_GPU_TIMING"] == "1"

    static func submit(
        input: RenderTracePhaseInput,
        tile: RenderTraceTile,
        slot: InFlightTraceSlot,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        traceDispatchGroup: DispatchGroup,
        ioQueue: DispatchQueue
    ) {
        RenderTraceTileSupport.configureSlot(input: input, slot: slot, tile: tile)

        traceDispatchGroup.enter()
        let cmd = RenderTraceTileSupport.makeCommandBuffer(input: input, slot: slot, tile: tile)
        cmd.addCompletedHandler { cmdBuf in
            if gpuTimingEnabled {
                let ms = (cmdBuf.gpuEndTime - cmdBuf.gpuStartTime) * 1000.0
                print(String(format: "gpu-timing tile=%d px=%d status=%d gpu_ms=%.2f", tile.ordinal, tile.pixelCount, cmdBuf.status.rawValue, ms))
            }
            ioQueue.async {
                defer {
                    inFlightSemaphore.signal()
                    traceDispatchGroup.leave()
                }
                if runtime.currentError() != nil { return }
                if cmdBuf.status != .completed {
                    runtime.storeErrorIfNeeded(
                        cmdBuf.error ?? NSError(
                            domain: "Blackhole",
                            code: 70,
                            userInfo: [NSLocalizedDescriptionKey: "trace command buffer failed"]
                        )
                    )
                    return
                }
                do {
                    let completion = try RenderTraceCompletion.processTile(input: input, slot: slot, tile: tile)
                    runtime.recordTileCompletion(completion, tile: tile)
                } catch {
                    runtime.storeErrorIfNeeded(error)
                    return
                }
                runtime.emitTraceProgress(tile: tile, traceTileTotal: input.traceTileTotal)
            }
        }
        cmd.commit()
    }
}
