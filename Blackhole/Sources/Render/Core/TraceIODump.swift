import Foundation
import Metal

/// Opt-in capture of the exact kernel inputs and outputs of one render, for
/// replaying the trace and collision->linear stages on another backend
/// (tools/cuda_probe).  Active only when BH_DUMP_TRACE_IO names a directory;
/// otherwise every entry point returns immediately.  Host-side only: it reads
/// buffers the renderer already filled and never changes what is dispatched.
enum TraceIODump {
    static let directory: String? = {
        let value = ProcessInfo.processInfo.environment["BH_DUMP_TRACE_IO"] ?? ""
        return value.isEmpty ? nil : value
    }()

    static var enabled: Bool { directory != nil }

    /// BH_DUMP_TRACE_IO_ONLY=1 (with BH_DUMP_TRACE_IO): capture the inputs of
    /// one frame without tracing it.  Trace dispatches are skipped and the
    /// process exits once the compose inputs before the cloud solve are
    /// written.  Used to prepare video frames for another backend.
    static let captureOnly: Bool = {
        directory != nil && ProcessInfo.processInfo.environment["BH_DUMP_TRACE_IO_ONLY"] == "1"
    }()

    static func finishCaptureOnly() -> Never {
        writeText("capture_complete.txt", "capture-only\n")
        print("info: BH_DUMP_TRACE_IO_ONLY capture written to \(directory ?? "")")
        exit(0)
    }

    private static let lock = NSLock()
    private static var written = Set<String>()

    /// Writes `bytes` once per name (later calls with the same name are ignored).
    static func writeOnce(_ name: String, bytes: UnsafeRawPointer, count: Int) {
        guard let directory else { return }
        lock.lock()
        defer { lock.unlock() }
        guard !written.contains(name) else { return }
        written.insert(name)
        try? FileManager.default.createDirectory(atPath: directory, withIntermediateDirectories: true)
        let url = URL(fileURLWithPath: directory).appendingPathComponent(name)
        do {
            try Data(bytes: bytes, count: count).write(to: url)
        } catch {
            FileHandle.standardError.write(Data("warn: BH_DUMP_TRACE_IO write \(name) failed: \(error)\n".utf8))
        }
    }

    static func writeOnce<T>(_ name: String, value: T) {
        var copy = value
        withUnsafeBytes(of: &copy) { raw in
            writeOnce(name, bytes: raw.baseAddress!, count: MemoryLayout<T>.stride)
        }
    }

    /// GPU-private buffers are copied through a shared staging buffer first.
    static func writeOnce(_ name: String, buffer: MTLBuffer, count: Int,
                          queue: MTLCommandQueue? = nil) {
        let length = min(count, buffer.length)
        guard buffer.storageMode == .private else {
            writeOnce(name, bytes: buffer.contents(), count: length)
            return
        }
        guard let queue,
              let staging = buffer.device.makeBuffer(length: length, options: .storageModeShared),
              let command = queue.makeCommandBuffer(),
              let blit = command.makeBlitCommandEncoder() else {
            FileHandle.standardError.write(Data("warn: BH_DUMP_TRACE_IO cannot read private buffer \(name)\n".utf8))
            return
        }
        blit.copy(from: buffer, sourceOffset: 0, to: staging, destinationOffset: 0, size: length)
        blit.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        writeOnce(name, bytes: staging.contents(), count: length)
    }

    static func writeText(_ name: String, _ text: String) {
        Data(text.utf8).withUnsafeBytes { raw in
            writeOnce(name, bytes: raw.baseAddress!, count: raw.count)
        }
    }
}
