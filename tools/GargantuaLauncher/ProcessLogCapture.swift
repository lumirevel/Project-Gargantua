import Foundation

/// Runs a child process while capturing arbitrarily large stdout/stderr without
/// a bounded Pipe.  MRI bootstrap preparation can emit megabytes of clone,
/// compiler, and Athena logs; waiting for the child before draining a Pipe can
/// deadlock once the kernel pipe buffer fills.
enum ProcessLogCapture {
    struct Result {
        let terminationStatus: Int32
        let output: Data
    }

    static func run(_ process: Process) throws -> Result {
        let fileManager = FileManager.default
        let logURL = fileManager.temporaryDirectory
            .appendingPathComponent("gargantua-process-\(UUID().uuidString).log")
        guard fileManager.createFile(atPath: logURL.path, contents: nil) else {
            throw NSError(
                domain: "GargantuaLauncher.ProcessLogCapture",
                code: 1,
                userInfo: [NSLocalizedDescriptionKey: "Could not create the temporary process log."]
            )
        }
        defer { try? fileManager.removeItem(at: logURL) }

        let logHandle = try FileHandle(forWritingTo: logURL)
        process.standardOutput = logHandle
        process.standardError = logHandle
        do {
            try process.run()
            process.waitUntilExit()
            try logHandle.synchronize()
            try logHandle.close()
        } catch {
            try? logHandle.close()
            throw error
        }
        return Result(
            terminationStatus: process.terminationStatus,
            output: try Data(contentsOf: logURL, options: [.mappedIfSafe])
        )
    }
}
