import Foundation
import Metal

enum RenderTraceSubmission {
    // Diagnostic: BH_GPU_TIMING=1 prints each trace command buffer's GPU time.
    static let gpuTimingEnabled = ProcessInfo.processInfo.environment["BH_GPU_TIMING"] == "1"

    /// How many times one trace tile is re-submitted after macOS discarded
    /// its command buffer during a GPU recovery. BH_TRACE_GPU_RETRIES
    /// overrides it (0 disables).
    static let maxGPURecoveryRetries: Int = {
        if let raw = ProcessInfo.processInfo.environment["BH_TRACE_GPU_RETRIES"],
           let value = Int(raw), value >= 0 {
            return min(value, 10)
        }
        return 3
    }()

    /// IOGPU callback reasons that say the command buffer was thrown away by
    /// the system, not that our kernel faulted:
    /// 5 = innocent victim of another context's hang/recovery,
    /// 14 = killed because the GPU was needed for UI interactivity
    /// (e.g. WindowServer frames while the screen is being captured).
    /// A hang blamed on our own buffer (3) or a page fault is not retried.
    static func gpuRecoveryReason(_ error: Error?) -> String? {
        guard let error = error as NSError? else { return nil }
        if let underlying = error.userInfo[NSUnderlyingErrorKey] as? NSError,
           underlying.domain == "IOGPUCommandQueueErrorDomain" {
            switch underlying.code {
            case 5: return "innocent-victim"
            case 14: return "impacting-interactivity"
            default: return nil
            }
        }
        let text = error.localizedDescription
        if text.contains("kIOGPUCommandBufferCallbackErrorInnocentVictim") {
            return "innocent-victim"
        }
        if text.contains("kIOGPUCommandBufferCallbackErrorImpactingInteractivity") {
            return "impacting-interactivity"
        }
        return nil
    }

    /// Re-running a tile is only safe when its command buffer overwrites its
    /// outputs. Direct-linear, ray-bundle and observer-worldline traces
    /// accumulate GPU atomics (buffers 3/9) that a partially executed,
    /// discarded buffer may already have touched.
    static func tileIsIdempotent(_ input: RenderTracePhaseInput) -> Bool {
        !input.directLinearEnabled &&
            input.params.rayBundleSSAA == 0 &&
            !input.observerWorldlineEnabled
    }

    static func submit(
        input: RenderTracePhaseInput,
        tile: RenderTraceTile,
        slot: InFlightTraceSlot,
        releaseSlot: @escaping () -> Void,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        traceDispatchGroup: DispatchGroup,
        ioQueue: DispatchQueue
    ) {
        RenderTraceTileSupport.configureSlot(input: input, slot: slot, tile: tile)

        traceDispatchGroup.enter()
        commitAttempt(
            attempt: 0,
            retryable: tileIsIdempotent(input),
            input: input,
            tile: tile,
            slot: slot,
            releaseSlot: releaseSlot,
            runtime: runtime,
            inFlightSemaphore: inFlightSemaphore,
            traceDispatchGroup: traceDispatchGroup,
            ioQueue: ioQueue
        )
    }

    private static func commitAttempt(
        attempt: Int,
        retryable: Bool,
        input: RenderTracePhaseInput,
        tile: RenderTraceTile,
        slot: InFlightTraceSlot,
        releaseSlot: @escaping () -> Void,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        traceDispatchGroup: DispatchGroup,
        ioQueue: DispatchQueue
    ) {
        // The slot keeps this tile's params until the semaphore is signalled,
        // so a retry re-encodes exactly the same work.
        let cmd = RenderTraceTileSupport.makeCommandBuffer(input: input, slot: slot, tile: tile)
        cmd.addCompletedHandler { cmdBuf in
            if gpuTimingEnabled {
                let ms = (cmdBuf.gpuEndTime - cmdBuf.gpuStartTime) * 1000.0
                print(String(format: "gpu-timing tile=%d px=%d status=%d gpu_ms=%.2f", tile.ordinal, tile.pixelCount, cmdBuf.status.rawValue, ms))
            }
            ioQueue.async {
                var finished = true
                defer {
                    if finished {
                        releaseSlot()
                        inFlightSemaphore.signal()
                        traceDispatchGroup.leave()
                    }
                }
                if runtime.currentError() != nil { return }
                if cmdBuf.status != .completed {
                    if retryable,
                       attempt < maxGPURecoveryRetries,
                       let reason = gpuRecoveryReason(cmdBuf.error) {
                        finished = false
                        let delay = 0.25 * Double(attempt + 1)
                        print("warn: trace tile \(tile.ordinal) discarded by GPU recovery (\(reason)); retry \(attempt + 1)/\(maxGPURecoveryRetries) in \(delay)s")
                        ioQueue.asyncAfter(deadline: .now() + delay) {
                            commitAttempt(
                                attempt: attempt + 1,
                                retryable: retryable,
                                input: input,
                                tile: tile,
                                slot: slot,
                                releaseSlot: releaseSlot,
                                runtime: runtime,
                                inFlightSemaphore: inFlightSemaphore,
                                traceDispatchGroup: traceDispatchGroup,
                                ioQueue: ioQueue
                            )
                        }
                        return
                    }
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
