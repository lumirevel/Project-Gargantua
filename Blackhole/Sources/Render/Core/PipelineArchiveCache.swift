import Foundation
import Metal

/// Persistent on-disk cache of compiled compute pipelines (MTLBinaryArchive).
///
/// The OS shader cache is per executable, so every fresh DerivedData build
/// (one per worktree) recompiled each specialization from scratch: 30-60 s
/// per geodesic trace kernel. This cache is keyed by content instead:
///
///     <root>/<os build>-<gpu name>/<metallib sha256>/<kernel>-<fc key>.binarchive
///
/// so any binary carrying the same metallib reuses the compiled GPU code.
/// Metal itself validates each lookup against the function and its constants
/// (a mismatch is a miss, never a wrong pipeline), so the cache cannot change
/// output. Any cache failure falls back to the normal compile path.
///
/// Environment:
///   BH_PIPELINE_ARCHIVE=0       disable
///   BH_PIPELINE_ARCHIVE_DIR     root (default ~/Library/Caches/Blackhole/PipelineArchives)
struct PipelineArchiveCache {
    /// Library directories kept per device directory (most recently used).
    static let keepLibraries = 8

    let directory: URL
    let trace: Bool

    init?(device: MTLDevice, librarySHA256: String, trace: Bool) {
        let env = ProcessInfo.processInfo.environment
        if env["BH_PIPELINE_ARCHIVE"] == "0" || librarySHA256.isEmpty { return nil }
        let root: URL
        if let custom = env["BH_PIPELINE_ARCHIVE_DIR"], !custom.isEmpty {
            root = URL(fileURLWithPath: custom, isDirectory: true)
        } else if let caches = FileManager.default.urls(
            for: .cachesDirectory, in: .userDomainMask
        ).first {
            root = caches.appendingPathComponent("Blackhole/PipelineArchives", isDirectory: true)
        } else {
            return nil
        }
        let deviceKey = Self.sanitize(
            "\(ProcessInfo.processInfo.operatingSystemVersionString)-\(device.name)"
        )
        let deviceDir = root.appendingPathComponent(deviceKey, isDirectory: true)
        let dir = deviceDir.appendingPathComponent(librarySHA256, isDirectory: true)
        do {
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        } catch {
            if trace { Self.log("pipeline-archive disabled reason=\(error.localizedDescription)") }
            return nil
        }
        // Mark this library as recently used, then prune the oldest ones.
        try? FileManager.default.setAttributes(
            [.modificationDate: Date()], ofItemAtPath: dir.path
        )
        Self.prune(deviceDir: deviceDir, keep: Self.keepLibraries)
        self.directory = dir
        self.trace = trace
    }

    /// Returns a pipeline from the archive, or compiles it, stores it, and
    /// returns it. Never throws for cache problems; compile errors propagate.
    func pipeline(
        device: MTLDevice,
        function: MTLFunction,
        name: String,
        constantsKey: String
    ) throws -> MTLComputePipelineState {
        let url = directory.appendingPathComponent(
            Self.sanitize("\(name)-\(constantsKey)") + ".binarchive"
        )
        let descriptor = MTLComputePipelineDescriptor()
        descriptor.computeFunction = function

        if FileManager.default.fileExists(atPath: url.path) {
            let archiveDescriptor = MTLBinaryArchiveDescriptor()
            archiveDescriptor.url = url
            if let archive = try? device.makeBinaryArchive(descriptor: archiveDescriptor) {
                descriptor.binaryArchives = [archive]
                if let state = try? device.makeComputePipelineState(
                    descriptor: descriptor,
                    options: [.failOnBinaryArchiveMiss],
                    reflection: nil
                ) {
                    if trace { Self.log("pipeline-archive hit \(name)") }
                    return state
                }
            }
            if trace { Self.log("pipeline-archive stale \(name)") }
            descriptor.binaryArchives = nil
        }

        // Miss: compile into a fresh archive, publish it atomically, then
        // build the pipeline from it (no second backend compile).
        do {
            let archive = try device.makeBinaryArchive(descriptor: MTLBinaryArchiveDescriptor())
            try archive.addComputePipelineFunctions(descriptor: descriptor)
            let tmp = directory.appendingPathComponent(
                ".\(url.lastPathComponent).\(UUID().uuidString).tmp"
            )
            try archive.serialize(to: tmp)
            if rename(tmp.path, url.path) != 0 {
                _ = tmp.withUnsafeFileSystemRepresentation { unlink($0!) }
            } else if trace {
                Self.log("pipeline-archive stored \(name)")
            }
            descriptor.binaryArchives = [archive]
            return try device.makeComputePipelineState(
                descriptor: descriptor, options: [], reflection: nil
            )
        } catch {
            if MetalPipelines.isCompilerServiceUnavailable(error) { throw error }
            if trace { Self.log("pipeline-archive error \(name) \(error.localizedDescription)") }
            descriptor.binaryArchives = nil
            return try device.makeComputePipelineState(function: function)
        }
    }

    private static func prune(deviceDir: URL, keep: Int) {
        let fm = FileManager.default
        guard let entries = try? fm.contentsOfDirectory(
            at: deviceDir,
            includingPropertiesForKeys: [.contentModificationDateKey, .isDirectoryKey]
        ) else { return }
        let dirs = entries.compactMap { url -> (URL, Date)? in
            guard let values = try? url.resourceValues(
                forKeys: [.contentModificationDateKey, .isDirectoryKey]
            ), values.isDirectory == true else { return nil }
            return (url, values.contentModificationDate ?? .distantPast)
        }.sorted { $0.1 > $1.1 }
        for (url, _) in dirs.dropFirst(keep) {
            try? fm.removeItem(at: url)
        }
    }

    private static func sanitize(_ text: String) -> String {
        let allowed = CharacterSet.alphanumerics.union(CharacterSet(charactersIn: "-_."))
        return String(text.unicodeScalars.map { allowed.contains($0) ? Character($0) : "_" })
    }

    private static func log(_ message: String) {
        FileHandle.standardError.write(Data((message + "\n").utf8))
    }
}
