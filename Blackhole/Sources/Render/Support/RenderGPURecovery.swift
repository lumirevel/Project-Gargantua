import Darwin
import Foundation
import Metal

/// What a failed command buffer means for the work it carried.  Nothing here
/// changes what is computed: work is either computed again from the same inputs
/// or the render stops.
enum GPUFailure: Equatable {
    /// macOS threw the buffer away; our kernel did not fault.
    case discarded(String)
    /// The restart was blamed on this buffer (hang or timeout).
    case hang
    /// macOS no longer accepts work from this queue: only a new process helps.
    case blocked
    case fatal
}

enum RenderGPURecovery {
    /// Hangs in a row, without a finished tile between them, before a trace
    /// pass gives up: 64, 32 and 16 pixels, then three times 8.
    static let maxHangs = 6

    static func classify(_ error: Error?) -> GPUFailure {
        guard let error = error as NSError? else { return .fatal }
        if let underlying = error.userInfo[NSUnderlyingErrorKey] as? NSError,
           underlying.domain == "IOGPUCommandQueueErrorDomain" {
            switch underlying.code {
            case 2, 3: return .hang
            case 4: return .blocked
            // 5 = innocent victim of another context's hang/recovery,
            // 14 = killed because the GPU was needed for UI interactivity
            // (e.g. WindowServer frames while the screen is being captured).
            case 5: return .discarded("innocent-victim")
            case 14: return .discarded("impacting-interactivity")
            default: return .fatal
            }
        }
        let text = error.localizedDescription
        if text.contains("ErrorInnocentVictim") { return .discarded("innocent-victim") }
        if text.contains("ErrorImpactingInteractivity") { return .discarded("impacting-interactivity") }
        if text.contains("ErrorHang") || text.contains("ErrorTimeout") { return .hang }
        if text.contains("ErrorSubmissionsIgnored") { return .blocked }
        return .fatal
    }

    /// Wait before retry `attempt` (0-based): 0.25 s doubling, capped at 5 s.
    static func delay(attempt: Int) -> Double {
        min(0.25 * pow(2.0, Double(min(attempt, 8))), 5.0)
    }

    static func isGPUError(_ error: Error) -> Bool {
        let e = error as NSError
        return e.domain == MTLCommandBufferErrorDomain || e.domain == "IOGPUCommandQueueErrorDomain"
    }

    /// Encodes, submits and waits for one command buffer.  A buffer macOS
    /// discarded or that hung is encoded and submitted again; `reset` first
    /// undoes what a partly executed buffer may have accumulated.
    static func run(
        _ queue: MTLCommandQueue, _ what: String, reset: () -> Void = {},
        encode: (MTLCommandBuffer) -> Void
    ) throws {
        var attempt = 0, hangs = 0
        while true {
            guard let cmd = queue.makeCommandBuffer() else {
                throw NSError(domain: "Blackhole", code: 70, userInfo: [
                    NSLocalizedDescriptionKey: "no command buffer for \(what)"])
            }
            encode(cmd)
            cmd.commit()
            cmd.waitUntilCompleted()
            let error = RenderGPUFaults.shared?.error(for: what) ?? (cmd.status == .completed ? nil : cmd.error ?? cmd.failure(what))
            guard let error else { return }
            switch classify(error) {
            case .discarded where attempt < 20: break
            case .hang where hangs < 3: hangs += 1
            default: throw error
            }
            print("warn: \(what) lost on the GPU (\(classify(error))); computing it again")
            RenderEvents.shared?.gpuRetry(attempt: attempt + 1, message: what)
            Thread.sleep(forTimeInterval: delay(attempt: attempt))
            attempt += 1
            reset()
        }
    }
}

extension MTLCommandBuffer {
    /// Waits, and throws unless the work was really done: a buffer that macOS
    /// discarded leaves its outputs stale without any other sign.
    func finish(_ what: String) throws {
        waitUntilCompleted()
        if status != .completed { throw error ?? failure(what) }
    }

    fileprivate func failure(_ what: String) -> NSError {
        NSError(domain: "Blackhole", code: 70, userInfo: [
            NSLocalizedDescriptionKey: "\(what) command buffer failed (status \(status.rawValue))"])
    }
}

/// Test only.  BH_TEST_GPU_FAULTS="hang@100,victim@7,blocked@30,hang@lens" makes
/// the first submission of trace tile 100, 7, 30 or of the named compose step
/// count as failed; an entry works once, and only before the first relaunch.
/// "always-hang@100" works every time.
final class RenderGPUFaults: @unchecked Sendable {
    static let shared = RenderGPUFaults()
    private let lock = NSLock()
    private var entries: [(kind: String, target: String)]

    private init?() {
        let env = ProcessInfo.processInfo.environment
        guard let raw = env["BH_TEST_GPU_FAULTS"], !raw.isEmpty else { return nil }
        entries = raw.split(separator: ",").compactMap {
            let p = $0.split(separator: "@", maxSplits: 1).map(String.init)
            return p.count == 2 ? (p[0], p[1]) : nil
        }
        if RenderRelaunch.count > 0 { entries.removeAll { !$0.kind.hasPrefix("always-") } }
        print("warn: BH_TEST_GPU_FAULTS is set; GPU failures are simulated")
    }

    func error(for target: String) -> Error? {
        lock.lock(); defer { lock.unlock() }
        guard let i = entries.firstIndex(where: { $0.target == target }) else { return nil }
        let kind = entries[i].kind.replacingOccurrences(of: "always-", with: "")
        if entries[i].kind == kind { entries.remove(at: i) }
        let code = ["hang": 3, "blocked": 4, "victim": 5, "ui": 14][kind] ?? 99
        return NSError(domain: MTLCommandBufferErrorDomain, code: 1, userInfo: [
            NSLocalizedDescriptionKey: "simulated \(kind)",
            NSUnderlyingErrorKey: NSError(domain: "IOGPUCommandQueueErrorDomain", code: code)])
    }
}

/// Replaces this process with a fresh copy of itself (same PID, same
/// arguments), which gets a new GPU context and continues from the tile journal.
enum RenderRelaunch {
    static let maxRelaunches = 20
    private static func number(_ key: String) -> Int { Int(ProcessInfo.processInfo.environment[key] ?? "") ?? 0 }
    static var count: Int { number("BH_RENDER_RELAUNCH") }
    /// The tile whose loss ended the trace (0: none).
    nonisolated(unsafe) static var failedTile = 0

    /// Returns only when relaunching makes no sense or failed.
    static func afterGPUFailure(_ error: Error, tilesDone: Int) {
        // The same tile, or no new tile, three times: something is really wrong.
        let stuck = count > 0 && (failedTile == number("BH_RENDER_RELAUNCH_TILE") || tilesDone <= number("BH_RENDER_RELAUNCH_TILES"))
            ? number("BH_RENDER_RELAUNCH_STUCK") + 1 : 0
        guard RenderGPURecovery.isGPUError(error), count < maxRelaunches, stuck < 2,
              let path = Bundle.main.executablePath else { return }
        print("warn: \((error as NSError).localizedDescription); starting the renderer again with \(tilesDone) finished tiles")
        fflush(stdout)
        setenv("BH_RENDER_RELAUNCH", String(count + 1), 1)
        setenv("BH_RENDER_RELAUNCH_TILES", String(tilesDone), 1)
        setenv("BH_RENDER_RELAUNCH_TILE", String(failedTile), 1)
        setenv("BH_RENDER_RELAUNCH_STUCK", String(stuck), 1)
        RenderEvents.shared?.keepAcrossRelaunch()
        Thread.sleep(forTimeInterval: 2)
        var argv = CommandLine.arguments.map { strdup($0) } + [nil]
        execv(path, &argv)
        FileHandle.standardError.write(Data("error: relaunch failed: \(String(cString: strerror(errno)))\n".utf8))
    }
}
