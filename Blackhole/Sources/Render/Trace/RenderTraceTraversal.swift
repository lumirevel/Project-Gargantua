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
    static func tiles(_ input: RenderTracePhaseInput) -> [RenderTraceTile] {
        let rowEnd = input.bandHeight > 0
            ? min(input.bandOriginY + input.bandHeight, input.height) : input.height
        var tiles: [RenderTraceTile] = []
        for y in stride(from: input.bandHeight > 0 ? input.bandOriginY : 0, to: rowEnd, by: input.effectiveTile) {
            for x in stride(from: 0, to: input.width, by: input.effectiveTile) {
                tiles.append(RenderTraceTile(
                    originX: x, originY: y,
                    width: min(input.effectiveTile, input.width - x),
                    height: min(input.effectiveTile, rowEnd - y),
                    ordinal: tiles.count + 1
                ))
            }
        }
        return tiles
    }

    static func forEachTile(
        _ tiles: [RenderTraceTile],
        input: RenderTracePhaseInput,
        runtime: RenderTraceRuntime,
        inFlightSemaphore: DispatchSemaphore,
        traceDispatchGroup: DispatchGroup,
        ioQueue: DispatchQueue
    ) throws {
        let slotPool = TraceSlotPool(count: input.maxInFlight)
        for tile in tiles {
            inFlightSemaphore.wait()
            if let error = runtime.currentError() {
                inFlightSemaphore.signal()
                throw error
            }
            let slotIndex = slotPool.acquire()
            RenderTraceSubmission.submit(
                input: input,
                tile: tile,
                slot: input.traceSlots[slotIndex],
                releaseSlot: { slotPool.release(slotIndex) },
                runtime: runtime,
                inFlightSemaphore: inFlightSemaphore,
                traceDispatchGroup: traceDispatchGroup,
                ioQueue: ioQueue
            )
        }
    }
}
