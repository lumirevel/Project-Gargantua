import Foundation
import Metal

/// Yield the GPU after macOS discards a trace buffer.
///
/// With two trace command buffers in flight the GPU never idles between
/// tiles, and while the display is busy macOS discards our buffers
/// ("impacting interactivity") over and over, whatever their length, until
/// the retries run out.  On the first such discard the trace drops to one
/// buffer in flight for the rest of the run: the CPU completion hop between
/// tiles gives other GPU clients a window.  Tiles and their results are
/// unchanged; only the submission rate is.
final class TraceInFlightBackoff {
    private let lock = NSLock()
    private let maxInFlight: Int
    private var engaged = false
    private var held = 0
    private let waiter = DispatchGroup()

    init(maxInFlight: Int) {
        self.maxInFlight = maxInFlight
    }

    func engage(_ semaphore: DispatchSemaphore) {
        lock.lock()
        if engaged || maxInFlight <= 1 {
            lock.unlock()
            return
        }
        engaged = true
        lock.unlock()
        let permits = maxInFlight - 1
        print("warn: trace in-flight \(maxInFlight) -> 1 after a GPU recovery discard (yielding the GPU between tiles)")
        waiter.enter()
        DispatchQueue.global(qos: .userInitiated).async {
            for _ in 0..<permits {
                semaphore.wait()
                self.lock.lock()
                self.held += 1
                self.lock.unlock()
            }
            self.waiter.leave()
        }
    }

    /// Returns the withheld permits; call once no tile is in flight (a
    /// semaphore must not be released below its initial value).
    func restore(_ semaphore: DispatchSemaphore) {
        waiter.wait()
        lock.lock()
        let count = held
        held = 0
        lock.unlock()
        for _ in 0..<count { semaphore.signal() }
    }
}

enum RenderTraceSubmission {
    // Diagnostic: BH_GPU_TIMING=1 prints each trace command buffer's GPU time.
    static let gpuTimingEnabled = ProcessInfo.processInfo.environment["BH_GPU_TIMING"] == "1"

    /// How many times one trace tile is re-submitted after macOS discarded
    /// its command buffer during a GPU recovery. A discarded buffer is not
    /// suspended: its work is lost and the tile restarts from scratch, and
    /// while the display stays busy several discards in a row are normal.
    /// BH_TRACE_GPU_RETRIES overrides it (0 disables).
    static let maxGPURecoveryRetries: Int = {
        if let raw = ProcessInfo.processInfo.environment["BH_TRACE_GPU_RETRIES"],
           let value = Int(raw), value >= 0 {
            return min(value, 100)
        }
        return 20
    }()

    /// Wait before retry `attempt` (0-based): 0.25 s doubling, capped at 5 s.
    static func gpuRecoveryDelay(attempt: Int) -> Double {
        min(0.25 * pow(2.0, Double(min(attempt, 8))), 5.0)
    }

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
                        runtime.inFlightBackoff?.engage(inFlightSemaphore)
                        let delay = gpuRecoveryDelay(attempt: attempt)
                        RenderEvents.shared?.gpuRetry(attempt: attempt + 1, message: "tile \(tile.ordinal): \(reason)")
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
                // Adaptive SSAA traces in dense chunks; its tiled passes only copy.
                if input.adaptive == nil { RenderEvents.shared?.advance(by: tile.pixelCount) }
            }
        }
        cmd.commit()
    }
}
