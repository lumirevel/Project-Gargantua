import Foundation

/// FIFO pool of in-flight trace slots. A slot goes back to the pool only when
/// its tile has finished (including any GPU-recovery retry), so a pending
/// retry never shares its slot with a newer tile. With in-order completion
/// this hands out slots in the same round-robin order as before.
final class TraceSlotPool {
    private var free: [Int]
    private let lock = NSLock()

    init(count: Int) {
        free = Array(0..<count)
    }

    func acquire() -> Int {
        lock.lock()
        defer { lock.unlock() }
        precondition(!free.isEmpty, "trace slot pool exhausted despite in-flight semaphore")
        return free.removeFirst()
    }

    func release(_ index: Int) {
        lock.lock()
        free.append(index)
        lock.unlock()
    }
}

enum RenderTraceTraversal {
    static func forEachTile(
        input: RenderTracePhaseInput,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        traceDispatchGroup: DispatchGroup,
        ioQueue: DispatchQueue
    ) throws {
        var traceTileIndex = 0
        let slotPool = TraceSlotPool(count: input.maxInFlight)
        let rowEnd = input.bandHeight > 0
            ? min(input.bandOriginY + input.bandHeight, input.height) : input.height
        var ty = input.bandHeight > 0 ? input.bandOriginY : 0
        while ty < rowEnd {
            var tx = 0
            while tx < input.width {
                let tile = RenderTraceTile(
                    originX: tx,
                    originY: ty,
                    width: min(input.effectiveTile, input.width - tx),
                    height: min(input.effectiveTile, rowEnd - ty),
                    ordinal: traceTileIndex + 1
                )
                traceTileIndex += 1

                inFlightSemaphore.wait()
                if let error = runtime.currentError() {
                    inFlightSemaphore.signal()
                    throw error
                }

                let slotIndex = slotPool.acquire()
                let slot = input.traceSlots[slotIndex]
                RenderTraceSubmission.submit(
                    input: input,
                    tile: tile,
                    slot: slot,
                    releaseSlot: { slotPool.release(slotIndex) },
                    runtime: runtime,
                    inFlightSemaphore: inFlightSemaphore,
                    traceDispatchGroup: traceDispatchGroup,
                    ioQueue: ioQueue
                )

                tx += tile.width
            }
            ty += min(input.effectiveTile, rowEnd - ty)
        }
    }
}
