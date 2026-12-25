import Foundation
import Metal

final class RenderTraceRuntime {
    private let linearCloudBins: Int
    private let totalOps: Int
    private let totalPixels: Int
    private let progressStep: Int
    private let useLinear32Intermediate: Bool

    private let errorLock = NSLock()
    private var storedError: Error?
    /// Set by RenderTracePhase; drops the trace to one buffer in flight
    /// after a GPU recovery discard.
    var inFlightBackoff: TraceInFlightBackoff?

    private var hangs = 0
    /// Called on the trace I/O queue.  False when it hung too often in a row.
    func spendHang() -> Bool {
        hangs += 1
        return hangs <= RenderGPURecovery.maxHangs
    }

    private(set) var linearCloudHistGlobal: [UInt32]
    private(set) var linearCloudSampleCount: UInt64 = 0
    private(set) var hitCount = 0
    private(set) var terminalCounts = [UInt32](
        repeating: 0,
        count: Int(RayTerminalStatus.adaptiveRejectLimit.rawValue) + 1
    )
    private(set) var terminalConsistencyFailures: UInt32 = 0
    private(set) var donePixels = 0
    private(set) var nextProgressMark: Int
    private(set) var lastProgressPrint = Date().timeIntervalSince1970

    init(
        linearCloudBins: Int,
        totalOps: Int,
        totalPixels: Int,
        progressStep: Int,
        useLinear32Intermediate: Bool
    ) {
        self.linearCloudBins = linearCloudBins
        self.totalOps = totalOps
        self.totalPixels = totalPixels
        self.progressStep = progressStep
        self.useLinear32Intermediate = useLinear32Intermediate
        self.linearCloudHistGlobal = [UInt32](repeating: 0, count: linearCloudBins)
        self.nextProgressMark = progressStep
    }

    func currentError() -> Error? {
        errorLock.lock()
        defer { errorLock.unlock() }
        return storedError
    }

    func storeErrorIfNeeded(_ error: Error) {
        errorLock.lock()
        if storedError == nil {
            storedError = error
        }
        errorLock.unlock()
    }

    func recordTileCompletion(
        _ completion: RenderTraceCompletionResult,
        tile: RenderTraceTile
    ) {
        hangs = 0
        hitCount += completion.localHits
        for index in terminalCounts.indices {
            let (sum, overflow) = terminalCounts[index].addingReportingOverflow(
                completion.terminalCounts[index]
            )
            if overflow {
                storeErrorIfNeeded(NSError(
                    domain: "Blackhole", code: 128,
                    userInfo: [NSLocalizedDescriptionKey:
                        "traced-ray terminal counter overflowed UInt32"]
                ))
            } else {
                terminalCounts[index] = sum
            }
        }
        let (consistencySum, consistencyOverflow) = terminalConsistencyFailures
            .addingReportingOverflow(completion.terminalConsistencyFailures)
        if consistencyOverflow {
            storeErrorIfNeeded(NSError(
                domain: "Blackhole", code: 128,
                userInfo: [NSLocalizedDescriptionKey:
                    "traced-ray consistency counter overflowed UInt32"]
            ))
        } else {
            terminalConsistencyFailures = consistencySum
        }
        if useLinear32Intermediate {
            for i in 0..<linearCloudBins {
                linearCloudHistGlobal[i] = linearCloudHistGlobal[i] &+ completion.linearCloudHist[i]
            }
            linearCloudSampleCount += completion.linearCloudSampleCount
        }

        donePixels += tile.pixelCount
    }

    func emitTraceProgress(tile: RenderTraceTile, traceTileTotal: Int) {
        let now = Date().timeIntervalSince1970
        guard donePixels >= totalPixels || donePixels >= nextProgressMark || (now - lastProgressPrint) >= 0.5 else {
            return
        }
        emitETAProgress(donePixels, totalOps, "swift_trace", "task=trace tile=\(tile.ordinal)/\(traceTileTotal)")
        lastProgressPrint = now
        while nextProgressMark <= donePixels {
            nextProgressMark += progressStep
        }
    }

    func finalizeHitCount(from directLinearHitCountBuf: MTLBuffer?) -> Int {
        guard let directLinearHitCountBuf else { return hitCount }
        return Int(directLinearHitCountBuf.contents().bindMemory(to: UInt32.self, capacity: 1).pointee)
    }

    func gpuTraceCounters(from directLinearHitCountBuf: MTLBuffer?) -> [UInt32] {
        guard let directLinearHitCountBuf,
              directLinearHitCountBuf.length >= ObserverWorldlineCounterLayout.count * MemoryLayout<UInt32>.stride else {
            return []
        }
        let values = directLinearHitCountBuf.contents().bindMemory(
            to: UInt32.self,
            capacity: ObserverWorldlineCounterLayout.count
        )
        return (0..<ObserverWorldlineCounterLayout.count).map { values[$0] }
    }

    func hostTraceCounters() -> [UInt32] {
        var counters = [UInt32](repeating: 0, count: ObserverWorldlineCounterLayout.count)
        counters[ObserverWorldlineCounterLayout.hitPixels] = UInt32(clamping: hitCount)
        for index in terminalCounts.indices {
            counters[ObserverWorldlineCounterLayout.terminalBase + index] = terminalCounts[index]
        }
        counters[ObserverWorldlineCounterLayout.consistencyFailureRays] = terminalConsistencyFailures
        return counters
    }

    func makeResult(
        overridingHitCount hitCountOverride: Int? = nil,
        worldlineTerminalCounts: [UInt32] = [],
        terminalExpectedRays: UInt64 = 0,
        terminalConsistencyFailures: UInt32 = 0,
        terminalLedgerComplete: Bool = false,
        terminalLedgerDiagnosticExemption: String = "none",
        terminalAccountingScope: String = "none"
    ) -> RenderTracePhaseResult {
        RenderTracePhaseResult(
            hitCount: hitCountOverride ?? hitCount,
            donePixels: donePixels,
            nextProgressMark: nextProgressMark,
            lastProgressPrint: lastProgressPrint,
            linearCloudHistGlobal: linearCloudHistGlobal,
            linearCloudSampleCount: linearCloudSampleCount,
            worldlineTerminalCounts: worldlineTerminalCounts,
            terminalExpectedRays: terminalExpectedRays,
            terminalConsistencyFailures: terminalConsistencyFailures,
            terminalLedgerComplete: terminalLedgerComplete,
            terminalLedgerDiagnosticExemption: terminalLedgerDiagnosticExemption,
            terminalAccountingScope: terminalAccountingScope
        )
    }
}
