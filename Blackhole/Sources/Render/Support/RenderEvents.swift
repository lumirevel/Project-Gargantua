import Darwin
import Foundation

/// Progress events for the render monitor (tools/render-monitor/EVENTS.md, v1).
///
/// The launcher passes the write end of a pipe in `BH_RENDER_EVENT_FD`; without
/// it `shared` is nil and every call site is a no-op.  A write never blocks and
/// a failed one never reaches the render: a full pipe drops the event (every
/// event is cumulative, so the next one repairs the picture) and a closed pipe
/// ends the reporting.  Nothing here reads or changes render state.
final class RenderEvents: @unchecked Sendable {
    enum Phase: String {
        case trace, refine, compose
    }

    static let shared = RenderEvents(environment: ProcessInfo.processInfo.environment)

    /// One line must fit PIPE_BUF (512 on macOS), or a write could be split.
    static let maxLineBytes = 512
    static let maxTextBytes = 160
    static let progressInterval: UInt64 = 250_000_000

    private let lock = NSLock()
    private var fd: Int32
    private var sequence = Int(ProcessInfo.processInfo.environment["BH_RENDER_EVENT_SEQUENCE"] ?? "") ?? 0
    private var frames: (first: Int, done: Int, total: Int)?
    private var batch: (first: Int, last: Int, start: UInt64)?
    private var phase: (name: Phase, done: Int, total: Int, start: UInt64)?
    private var phaseNanos: [Phase: UInt64] = [:]
    private var lastProgress: UInt64 = 0
    private var retries = 0

    init?(environment: [String: String]) {
        guard let raw = environment["BH_RENDER_EVENT_FD"], let fd = Int32(raw), fd > 2 else { return nil }
        // Only a pipe: a stale number must not write into another open file.
        var info = stat()
        guard fstat(fd, &info) == 0, info.st_mode & S_IFMT == S_IFIFO else { return nil }
        let flags = fcntl(fd, F_GETFL)
        guard flags >= 0, fcntl(fd, F_SETFL, flags | O_NONBLOCK) >= 0,
              fcntl(fd, F_SETNOSIGPIPE, 1) >= 0 else { return nil }
        // A child (ffmpeg) must not keep the pipe open after the render ends.
        _ = fcntl(fd, F_SETFD, FD_CLOEXEC)
        self.fd = fd
    }

    /// The frames this process renders; numbers are common to the whole job.
    func beginRun(first: Int, total: Int) {
        lock.lock(); defer { lock.unlock() }
        frames = (first, 0, total)
    }

    /// Conditions of the render; later calls add to or replace earlier values.
    func conditions(_ values: [String: Any?]) {
        lock.lock(); defer { lock.unlock() }
        send("run.conditions", ["values": values.compactMapValues { $0 }])
    }

    /// A decimal with few digits, so that the line stays short; nil when not finite.
    static func number(_ value: Double, digits: Int = 6) -> NSDecimalNumber? {
        value.isFinite ? NSDecimalNumber(string: String(format: "%.\(digits)g", value)) : nil
    }

    func beginBatch(first: Int, last: Int) {
        lock.lock(); defer { lock.unlock() }
        batch = (first, last, now())
        phase = nil
        phaseNanos = [:]
        send("batch.started", ["batch": ["first": first, "last": last]])
    }

    /// Starts a phase of the open batch.  A phase without work is skipped.
    func beginPhase(_ name: Phase, total: Int) {
        lock.lock(); defer { lock.unlock() }
        guard batch != nil, total > 0 else { return }
        closePhase()
        phase = (name, 0, total, now())
        sendProgress()
    }

    /// Called from GPU completion handlers: at most four lines per second.
    func advance(by count: Int) {
        lock.lock(); defer { lock.unlock() }
        addProgress(count)
    }

    /// The frame's image is written.
    func frameCompleted(_ frame: Int, path: String) {
        lock.lock(); defer { lock.unlock() }
        guard batch != nil, let f = frames else { return }
        if phase?.name == .compose { addProgress(1) }
        frames = (f.first, min(f.done + 1, f.total), f.total)
        send("frame.completed", ["frame": frame, "file": Self.clip((path as NSString).lastPathComponent)])
    }

    func endBatch() {
        lock.lock(); defer { lock.unlock() }
        guard let b = batch else { return }
        closePhase()
        send("batch.completed", [
            "batch": ["first": b.first, "last": b.last],
            "elapsedMs": Int((now() - b.start) / 1_000_000),
            "phaseMs": Dictionary(uniqueKeysWithValues: phaseNanos.map { ($0.key.rawValue, Int($0.value / 1_000_000)) }),
        ])
        batch = nil
    }

    /// The process replaces itself (RenderRelaunch): the pipe stays open and the
    /// numbering goes on.
    func keepAcrossRelaunch() {
        lock.lock(); defer { lock.unlock() }
        guard fd >= 0 else { return }
        _ = fcntl(fd, F_SETFD, 0)
        setenv("BH_RENDER_EVENT_SEQUENCE", String(sequence), 1)
    }

    func gpuRetry(attempt: Int, message: String) {
        lock.lock(); defer { lock.unlock() }
        retries += 1
        var fields: [String: Any] = ["attempt": attempt, "retries": retries, "message": Self.clip(message)]
        if let phase { fields["phase"] = phase.name.rawValue }
        send("gpu.retry", fields)
    }

    // MARK: - With the lock held

    private func now() -> UInt64 { DispatchTime.now().uptimeNanoseconds }

    private func closePhase() {
        if let p = phase { phaseNanos[p.name, default: 0] += now() - p.start }
        phase = nil
    }

    private func addProgress(_ count: Int) {
        guard let p = phase, p.done < p.total else { return }
        let done = min(p.done + count, p.total)
        phase = (p.name, done, p.total, p.start)
        if done == p.total || now() - lastProgress >= Self.progressInterval { sendProgress() }
    }

    private func sendProgress() {
        guard let b = batch, let p = phase else { return }
        lastProgress = now()
        send("batch.progress", ["batch": ["first": b.first, "last": b.last],
                                "phase": p.name.rawValue, "done": p.done, "total": p.total])
    }

    private func send(_ name: String, _ fields: [String: Any]) {
        guard fd >= 0, let f = frames else { return }
        sequence += 1  // a dropped event uses its number, so the reader can count it
        var event = fields
        event["v"] = 1
        event["event"] = name
        event["sequence"] = sequence
        event["timeMs"] = Int(Date().timeIntervalSince1970 * 1000)
        event["frames"] = ["first": f.first, "done": f.done, "total": f.total]
        guard var line = try? JSONSerialization.data(withJSONObject: event, options: .withoutEscapingSlashes) else { return }
        line.append(0x0A)
        guard line.count <= Self.maxLineBytes else { return }
        let written = line.withUnsafeBytes { write(fd, $0.baseAddress, $0.count) }
        if written < 0 && errno != EAGAIN && errno != EINTR { fd = -1 }
    }

    /// At most `maxTextBytes` of UTF-8, cut at a character.
    static func clip(_ text: String) -> String {
        var out = ""
        var bytes = 0
        for c in text {
            bytes += c.utf8.count
            if bytes > maxTextBytes { break }
            out.append(c)
        }
        return out
    }
}
