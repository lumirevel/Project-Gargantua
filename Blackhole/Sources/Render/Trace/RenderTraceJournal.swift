import CryptoKit
import Foundation

/// Finished trace tiles of a one-shot render, kept beside its HDR intermediate
/// (`<hdr>.tiles.jsonl`) until the render is complete.  After a GPU failure, a
/// crash, a kill or a reboot, the same command traces only the missing tiles.
///
/// A journal is used only for the identical render: same arguments, working
/// folder, BH_ environment, executable, metallib and input files (size and
/// date).  Each tile's pixels must still have the recorded SHA-256.
/// BH_RENDER_RESUME=0 turns it off.
final class RenderTraceJournal {
    struct Entry: Codable {
        let tile: Int, x: Int, y: Int, w: Int, h: Int
        let hits: Int, terminals: [UInt32]
        let cloud: [UInt32], samples: UInt64   // bin, count, bin, count, ...
        let sha256: String

        var piece: RenderTraceTile { RenderTraceTile(originX: x, originY: y, width: w, height: h, ordinal: tile) }
    }

    private struct Header: Codable { let schema: String, key: String }
    private static let schema = "blackhole-trace-tiles-v1"

    private let url: URL
    private let handle: FileHandle
    private let lock = NSLock()
    private var entries: [Int: [Entry]] = [:]
    private var pixels: [Int: Int] = [:]

    var tilesDone: Int { lock.lock(); defer { lock.unlock() }; return entries.count }
    var isEmpty: Bool { tilesDone == 0 }

    /// Expanded command line, set by main.swift.
    nonisolated(unsafe) static var arguments: [String] = []

    static func open(linearURL: URL, linearBytes: Int, width: Int) -> RenderTraceJournal? {
        guard ProcessInfo.processInfo.environment["BH_RENDER_RESUME"] != "0", let key = key() else { return nil }
        return try? RenderTraceJournal(linearURL: linearURL, linearBytes: linearBytes, width: width, key: key)
    }

    private init(linearURL: URL, linearBytes: Int, width: Int, key: String) throws {
        url = URL(fileURLWithPath: linearURL.path + ".tiles.jsonl")
        var kept = Data()
        if let old = try? Data(contentsOf: url),
           let linear = try? Data(contentsOf: linearURL, options: .alwaysMapped), linear.count == linearBytes {
            let lines = old.split(separator: 0x0A)
            let decoder = JSONDecoder()
            if let first = lines.first, let header = try? decoder.decode(Header.self, from: first),
               header.schema == Self.schema, header.key == key {
                for line in lines.dropFirst() {
                    guard let e = try? decoder.decode(Entry.self, from: line),
                          Self.hash(linear, e.piece, width) == e.sha256 else { continue }
                    entries[e.tile, default: []].append(e)
                    kept.append(contentsOf: line); kept.append(0x0A)
                }
            }
        }
        var head = try JSONEncoder().encode(Header(schema: Self.schema, key: key))
        head.append(0x0A)
        try (head + kept).write(to: url, options: .atomic)
        handle = try FileHandle(forWritingTo: url)
        try handle.seekToEnd()
    }

    /// Drops tiles that are only partly finished, then counts the others as
    /// traced.  Returns their pixels.
    func restore(into runtime: RenderTraceRuntime, tiles: [RenderTraceTile], cloudBins: Int) -> Int {
        lock.lock(); defer { lock.unlock() }
        var kept: [Int: [Entry]] = [:]
        var total = 0
        for tile in tiles {
            guard let e = entries[tile.ordinal], e.reduce(0, { $0 + $1.w * $1.h }) == tile.pixelCount else { continue }
            kept[tile.ordinal] = e
            total += tile.pixelCount
            for entry in e {
                var cloud = [UInt32](repeating: 0, count: cloudBins)
                for i in stride(from: 0, to: entry.cloud.count, by: 2) { cloud[Int(entry.cloud[i])] = entry.cloud[i + 1] }
                runtime.recordTileCompletion(RenderTraceCompletionResult(
                    localHits: entry.hits, terminalCounts: entry.terminals, terminalConsistencyFailures: 0,
                    linearCloudHist: cloud, linearCloudSampleCount: entry.samples
                ), tile: entry.piece)
            }
        }
        entries = kept
        return total
    }

    func contains(_ ordinal: Int) -> Bool { lock.lock(); defer { lock.unlock() }; return entries[ordinal] != nil }

    /// Called after the tile's pixels are in the HDR file.  A tile with a failed
    /// ray is not recorded, so that it is traced again.
    func append(_ c: RenderTraceCompletionResult, piece: RenderTraceTile, linear: UnsafeRawPointer, stride: Int) {
        let failed = [RayTerminalStatus.unset, .invalidState, .stepLimit, .adaptiveRejectLimit]
        guard c.terminalConsistencyFailures == 0, failed.allSatisfy({ c.terminalCounts[Int($0.rawValue)] == 0 }) else { return }
        var cloud: [UInt32] = []
        for (bin, n) in c.linearCloudHist.enumerated() where n > 0 { cloud += [UInt32(bin), n] }
        var sha = SHA256()
        sha.update(bufferPointer: UnsafeRawBufferPointer(start: linear, count: piece.pixelCount * stride))
        let entry = Entry(tile: piece.ordinal, x: piece.originX, y: piece.originY, w: piece.width, h: piece.height,
                          hits: c.localHits, terminals: c.terminalCounts, cloud: cloud, samples: c.linearCloudSampleCount,
                          sha256: Self.hex(sha.finalize()))
        guard var line = try? JSONEncoder().encode(entry) else { return }
        line.append(0x0A)
        lock.lock(); defer { lock.unlock() }
        // Only an aid: a full disk stops the render elsewhere, not here.
        guard (try? handle.write(contentsOf: line)) != nil else { return }
        entries[piece.ordinal, default: []].append(entry)
    }

    /// The render is complete.
    func remove() {
        try? handle.close()
        try? FileManager.default.removeItem(at: url)
    }

    private static func hash(_ linear: Data, _ t: RenderTraceTile, _ width: Int) -> String? {
        let px = MemoryLayout<SIMD4<Float>>.stride
        guard t.originX >= 0, t.originY >= 0, t.width > 0, t.height > 0, t.originX + t.width <= width,
              (t.originY + t.height) * width * px <= linear.count else { return nil }
        var sha = SHA256()
        linear.withUnsafeBytes { raw in
            for row in 0..<t.height {
                let start = ((t.originY + row) * width + t.originX) * px
                sha.update(bufferPointer: UnsafeRawBufferPointer(rebasing: raw[start..<start + t.width * px]))
            }
        }
        return hex(sha.finalize())
    }

    private static func hex(_ d: SHA256.Digest) -> String { d.map { String(format: "%02x", $0) }.joined() }

    private static func key() -> String? {
        guard !arguments.isEmpty, let executable = Bundle.main.executableURL?.resolvingSymlinksInPath(),
              let program = try? Data(contentsOf: executable, options: .alwaysMapped),
              let library = try? Data(contentsOf: executable.deletingLastPathComponent().appendingPathComponent("default.metallib"),
                                      options: .alwaysMapped) else { return nil }
        let outputs: Set = ["--output", "--image-out", "--hdr-out", "--linear32-out"]
        // Reporting, this mechanism and tests do not change the image.
        let env = ProcessInfo.processInfo.environment.filter {
            $0.key.hasPrefix("BH_") && !$0.key.hasPrefix("BH_RENDER_") && !$0.key.hasPrefix("BH_TEST_")
        }
        var parts = [hex(SHA256.hash(data: program)), hex(SHA256.hash(data: library)), FileManager.default.currentDirectoryPath]
        parts += arguments.dropFirst()
        parts += env.sorted { $0.key < $1.key }.map { "\($0.key)=\($0.value)" }
        var files = Array(env.values)
        for (i, a) in arguments.enumerated().dropFirst() where !outputs.contains(arguments[i - 1]) { files.append(a) }
        for f in files.sorted() where f.contains("/") {
            var s = stat()
            if stat(f, &s) == 0, s.st_mode & S_IFMT == S_IFREG { parts.append("\(f) \(s.st_size) \(s.st_mtimespec.tv_sec).\(s.st_mtimespec.tv_nsec)") }
        }
        return hex(SHA256.hash(data: Data(parts.joined(separator: "\u{0}").utf8)))
    }
}
