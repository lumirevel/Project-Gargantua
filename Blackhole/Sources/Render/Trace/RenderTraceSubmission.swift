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

    /// Re-running a tile is only safe when its command buffer overwrites its
    /// outputs. Direct-linear, ray-bundle and observer-worldline traces
    /// accumulate GPU atomics (buffers 3/9) that a partially executed,
    /// discarded buffer may already have touched.
    static func tileIsIdempotent(_ input: RenderTracePhaseInput) -> Bool {
        !input.directLinearEnabled &&
            input.params.rayBundleSSAA == 0 &&
            !input.observerWorldlineEnabled
    }

    /// A hang blamed on our own tile is traced again in quarters: a shorter
    /// buffer lets macOS take the GPU back in time.  Pixels do not depend on
    /// how a tile is cut.
    static func quarters(_ t: RenderTraceTile) -> [RenderTraceTile] {
        guard t.width >= 16, t.height >= 16 else { return [t] }
        let w = t.width / 2, h = t.height / 2
        return [(0, 0, w, h), (w, 0, t.width - w, h), (0, h, w, t.height - h), (w, h, t.width - w, t.height - h)].map {
            RenderTraceTile(originX: t.originX + $0.0, originY: t.originY + $0.1, width: $0.2, height: $0.3, ordinal: t.ordinal)
        }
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
        traceDispatchGroup.enter()
        let done = {
            releaseSlot()
            inFlightSemaphore.signal()
            traceDispatchGroup.leave()
        }
        commit([tile], attempt: 0, input: input, slot: slot, runtime: runtime,
               inFlightSemaphore: inFlightSemaphore, ioQueue: ioQueue, done: done)
    }

    /// Traces `pieces` one after another in one slot.  The slot keeps the first
    /// piece's params until it is finished, so a retry encodes the same work.
    private static func commit(
        _ pieces: [RenderTraceTile],
        attempt: Int,
        input: RenderTracePhaseInput,
        slot: InFlightTraceSlot,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        ioQueue: DispatchQueue,
        done: @escaping () -> Void
    ) {
        let tile = pieces[0]
        RenderTraceTileSupport.configureSlot(input: input, slot: slot, tile: tile)
        let cmd = RenderTraceTileSupport.makeCommandBuffer(input: input, slot: slot, tile: tile)
        cmd.addCompletedHandler { cmdBuf in
            if gpuTimingEnabled {
                let ms = (cmdBuf.gpuEndTime - cmdBuf.gpuStartTime) * 1000.0
                print(String(format: "gpu-timing tile=%d px=%d status=%d gpu_ms=%.2f", tile.ordinal, tile.pixelCount, cmdBuf.status.rawValue, ms))
            }
            ioQueue.async {
                if runtime.currentError() != nil { return done() }
                func again(_ next: [RenderTraceTile], attempt: Int, after delay: Double) {
                    ioQueue.asyncAfter(deadline: .now() + delay) {
                        commit(next, attempt: attempt, input: input, slot: slot, runtime: runtime,
                               inFlightSemaphore: inFlightSemaphore, ioQueue: ioQueue, done: done)
                    }
                }
                let simulated = RenderGPUFaults.shared?.error(for: String(tile.ordinal))
                if cmdBuf.status != .completed || simulated != nil {
                    let error = simulated ?? cmdBuf.error
                    let retryable = tileIsIdempotent(input) && attempt < maxGPURecoveryRetries
                    let delay = RenderGPURecovery.delay(attempt: attempt)
                    switch RenderGPURecovery.classify(error) {
                    case .discarded(let reason) where retryable:
                        runtime.inFlightBackoff?.engage(inFlightSemaphore)
                        RenderEvents.shared?.gpuRetry(attempt: attempt + 1, message: "tile \(tile.ordinal): \(reason)")
                        print("warn: trace tile \(tile.ordinal) discarded by GPU recovery (\(reason)); retry \(attempt + 1)/\(maxGPURecoveryRetries) in \(delay)s")
                        return again(pieces, attempt: attempt + 1, after: delay)
                    case .hang where retryable && runtime.spendHang():
                        runtime.inFlightBackoff?.engage(inFlightSemaphore)
                        let parts = quarters(tile)
                        RenderEvents.shared?.gpuRetry(attempt: attempt + 1, message: "tile \(tile.ordinal): hang, \(tile.width)x\(tile.height)")
                        print("warn: trace tile \(tile.ordinal) (\(tile.width)x\(tile.height)) hung the GPU; tracing it again in \(parts.count) part(s)")
                        return again(parts + pieces.dropFirst(), attempt: attempt + 1, after: 1)
                    default:
                        RenderRelaunch.failedTile = tile.ordinal
                        runtime.storeErrorIfNeeded(error ?? NSError(
                            domain: "Blackhole", code: 70,
                            userInfo: [NSLocalizedDescriptionKey: "trace command buffer failed"]
                        ))
                        return done()
                    }
                }
                do {
                    let completion = try RenderTraceCompletion.processTile(input: input, slot: slot, tile: tile)
                    runtime.recordTileCompletion(completion, tile: tile)
                    if let journal = input.journal, let linear = slot.linearTileBuf {
                        journal.append(completion, piece: tile, linear: linear.contents(), stride: input.linearStride)
                    }
                } catch {
                    runtime.storeErrorIfNeeded(error)
                    return done()
                }
                runtime.emitTraceProgress(tile: tile, traceTileTotal: input.traceTileTotal)
                // Adaptive SSAA traces in dense chunks; its tiled passes only copy.
                if input.adaptive == nil { RenderEvents.shared?.advance(by: tile.pixelCount) }
                if pieces.count > 1 { return again(Array(pieces.dropFirst()), attempt: 0, after: 0) }
                done()
            }
        }
        cmd.commit()
    }
}
