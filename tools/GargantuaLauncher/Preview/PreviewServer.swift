import AppKit
import Foundation

/// A run_pipeline.sh invocation (built on the main actor) that the server runs
/// off-actor to obtain the translated binary argv. All value types -> Sendable.
struct PreviewPipelineInvocation: Sendable {
    let executable: String
    let arguments: [String]
    let currentDirectory: String
    let environment: [String: String]
}

struct PreviewCommandResult: Sendable {
    let command: [String]?
    let diagnostic: String
}

/// Manages a persistent "warm" `Blackhole --serve` process so the interactive
/// preview reuses the same renderer as the final output without paying the
/// pipeline/atlas setup cost on every frame.
///
/// Lifecycle: `configure(token:…)` (re)launches the process whenever a setup
/// option (source, resolution, metric, exposure, …) changes; `render(camera:)`
/// streams a new camera to the running process. Camera updates coalesce — only
/// the most recent pose is rendered when the renderer frees up.
@MainActor
final class PreviewServer {
    private struct QueuedReconfig {
        let argvFile: String
        let setupToken: String
    }

    /// Called on the main actor with each freshly rendered frame.
    var onFrame: ((NSImage) -> Void)?
    /// Called when a current renderer failure makes the previously published
    /// image unsafe to present as evidence for the active request/setup.
    var onFrameInvalidated: ((String) -> Void)?
    /// Called with short status strings for the HUD.
    var onStatus: ((Bool, String) -> Void)?
    /// Called after a reconfig's frame has been delivered — the model uses it to
    /// ladder-refine the (deliberately low-res, fast-profile) adjusted view.
    var onReconfigApplied: (() -> Void)?
    /// Called only when the renderer acknowledges the matching atlas-time
    /// request. The phase/quality binding lets the model refine after a paused
    /// full-profile frame without mistaking an older coalesced Play frame for
    /// the requested settle point.
    var onAtlasTimeApplied: ((Double, Bool) -> Void)?

    private var process: Process?
    private var stdinHandle: FileHandle?
    private var token = ""
    private var imageOut = ""
    private var ready = false
    private var launching = false
    private var launchGeneration = 0

    private var latestCamera: (pose: String, fast: Bool)?  // most recent requested pose
    private var pendingAtlasTime: (phase: Double, fast: Bool)?
    private var sentCamera: String?       // pose/command key currently being rendered
    private var sentSequence: Int?
    private var sentAtlasTime: (phase: Double, fast: Bool)?
    private var pendingReconfig: QueuedReconfig?  // argv file for an interpreter-only recompose
    private var sentReconfig: QueuedReconfig?
    private var seq = 0

    /// True when the warm process exists or is being launched — i.e. an
    /// interpreter-only `reconfig` can be applied (immediately when ready, or queued
    /// in `pendingReconfig` until SERVE_READY pumps it). Reconfigs queued before a
    /// relaunch are dropped in `shutdown()` so they can't cross setups.
    var canReconfigure: Bool { process != nil || launching }
    func canReconfigure(setupToken: String) -> Bool {
        setupToken == token && canReconfigure
    }
    private var lineBuffer = ""
    private var diagnosticTail = ""
    private var firstFrameDeadline = Date.distantFuture
    private var receivedFirstFrame = false
    private var firstFrameWarning: DispatchWorkItem?

    /// PATH the launcher uses for child processes.
    private static let pathValue: String = {
        let base = ProcessInfo.processInfo.environment["PATH"]
        return [base, "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin",
                "/usr/sbin", "/sbin", "/Applications/Xcode.app/Contents/Developer/usr/bin"]
            .compactMap { $0 }.joined(separator: ":")
    }()

    /// (Re)launch the serve process for the given setup token. `commandProvider`
    /// runs off the main actor and returns the fully translated binary argv (via
    /// run_pipeline.sh BH_PRINT_CMD); `imageOut` is where each frame is written.
    func configure(token newToken: String,
                   imageOut: String,
                   commandProvider: @escaping @Sendable () -> PreviewCommandResult) {
        // Same setup already running or being launched -> reuse it.
        if newToken == token && (process != nil || launching) { return }
        token = newToken
        self.imageOut = imageOut
        relaunch(commandProvider: commandProvider)
    }

    /// Request a render of this camera pose ("camX camY camZ fov roll width height").
    /// `fast` renders with the drag-grade trace profile (bigger integrator steps) —
    /// used while the camera is moving and for intermediate refine rungs; the
    /// ladder-top frame always renders full quality.
    func render(camera: String, fast: Bool = false) {
        latestCamera = (pose: camera, fast: fast)
        pumpIfIdle()
    }

    func renderAtlasTime(_ phase: Double, fast: Bool = false, certifiedRadiativeTeff: Bool) {
        guard certifiedRadiativeTeff else {
            onStatus?(false, "MRI time render rejected: source has no certified radiative T_eff.")
            return
        }
        pendingAtlasTime = (phase: phase, fast: fast)
        pumpIfIdle()
    }

    /// Apply an interpreter-only change (exposure / look / eye) to the CURRENT view
    /// by handing the warm process a freshly resolved argv file. The renderer reuses
    /// its warm runtime and last camera — no relaunch, no re-warm.
    @discardableResult
    func reconfig(argvFile: String, setupToken: String) -> Bool {
        guard canReconfigure(setupToken: setupToken) else {
            removeReconfigFile(argvFile)
            return false
        }
        if let pendingReconfig {
            removeReconfigFile(pendingReconfig.argvFile)
        }
        pendingReconfig = QueuedReconfig(argvFile: argvFile, setupToken: setupToken)
        pumpIfIdle()
        return true
    }

    func shutdown() {
        launchGeneration += 1
        launching = false
        // A queued interpreter recompose belongs to the OLD setup's argv; if it
        // survived a relaunch it would fire after the new SERVE_READY and override
        // the fresh process's config with the stale (old-source) arguments.
        cleanupPendingReconfigs()
        if let stdinHandle {
            try? stdinHandle.write(contentsOf: Data("quit\n".utf8))
        }
        process?.terminate()
        process = nil
        stdinHandle = nil
        ready = false
        latestCamera = nil
        pendingAtlasTime = nil
        sentCamera = nil
        sentSequence = nil
        sentAtlasTime = nil
        lineBuffer = ""
        diagnosticTail = ""
        receivedFirstFrame = false
        firstFrameWarning?.cancel()
        firstFrameWarning = nil
    }

    // MARK: - Launch

    private func relaunch(commandProvider: @escaping @Sendable () -> PreviewCommandResult) {
        shutdown()
        launching = true
        launchGeneration += 1
        let generation = launchGeneration
        onStatus?(true, "Starting renderer…")

        DispatchQueue.global(qos: .userInitiated).async {
            let result = commandProvider()
            DispatchQueue.main.async {
                guard generation == self.launchGeneration else { return }
                self.launching = false
                guard let command = result.command, command.count >= 2 else {
                    let detail = result.diagnostic.isEmpty ? "no command was produced" : result.diagnostic
                    self.onFrameInvalidated?("renderer/source preparation failed")
                    self.onStatus?(false, "Renderer/source preparation failed: \(detail)")
                    return
                }
                self.startProcess(command: command, generation: generation)
            }
        }
    }

    private func startProcess(command: [String], generation: Int) {
        let process = Process()
        let stdinPipe = Pipe()
        let stdoutPipe = Pipe()
        process.executableURL = URL(fileURLWithPath: command[0])
        process.arguments = Array(command.dropFirst()) + ["--serve"]
        var env = ProcessInfo.processInfo.environment
        env["PATH"] = Self.pathValue
        env["BH_COLLISIONS_OUT"] = "/private/tmp/gargantua_gui_serve_collisions.bin"
        env["BH_ETA_RELAY"] = "none"
        process.environment = env
        process.standardInput = stdinPipe
        process.standardOutput = stdoutPipe
        // Startup/configuration failures are commonly written to stderr. Merge
        // it into the protocol pipe and retain a bounded tail so an unexpected
        // renderer exit becomes an actionable GUI message instead of a preview
        // that remains stuck on "Warming up…".
        process.standardError = stdoutPipe

        let readHandle = stdoutPipe.fileHandleForReading
        readHandle.readabilityHandler = { handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            Task { @MainActor in
                guard generation == self.launchGeneration else { return }
                self.ingest(text)
            }
        }
        process.terminationHandler = { [weak self] terminated in
            readHandle.readabilityHandler = nil
            Task { @MainActor [weak self] in
                guard let self,
                      generation == self.launchGeneration,
                      self.process === terminated else { return }
                self.process = nil
                self.stdinHandle = nil
                self.ready = false
                self.sentCamera = nil
                self.sentSequence = nil
                self.sentAtlasTime = nil
                self.finishSentReconfig()
                let detail = self.lastRendererDiagnostic()
                let suffix = detail.isEmpty ? "exit status \(terminated.terminationStatus)" : detail
                try? FileManager.default.removeItem(atPath: self.imageOut)
                self.onFrameInvalidated?("renderer stopped")
                self.onStatus?(false, "Renderer stopped: \(suffix)")
            }
        }

        do {
            try process.run()
            self.process = process
            self.stdinHandle = stdinPipe.fileHandleForWriting
            self.ready = false
            self.lineBuffer = ""
            self.diagnosticTail = ""
            self.firstFrameDeadline = Date().addingTimeInterval(45)
            self.receivedFirstFrame = false
            let warning = DispatchWorkItem { [weak self, weak process] in
                guard let self,
                      let process,
                      generation == self.launchGeneration,
                      self.process === process,
                      !self.receivedFirstFrame,
                      Date() >= self.firstFrameDeadline else { return }
                self.onStatus?(true, "First frame is still pending (Metal warm-up or a stall); preparation and renderer logs are captured.")
            }
            self.firstFrameWarning = warning
            DispatchQueue.main.asyncAfter(deadline: .now() + 45, execute: warning)
            onStatus?(true, "Warming up…")
        } catch {
            try? FileManager.default.removeItem(atPath: imageOut)
            onFrameInvalidated?("renderer start failed")
            onStatus?(false, "Failed to start renderer: \(error.localizedDescription)")
        }
    }

    // MARK: - Protocol

    /// The initial frame 0 is publishable only when no newer request is in
    /// flight. Every requested frame must acknowledge the exact sent sequence.
    /// Keep this pure decision separately executable in the protocol harness.
    nonisolated static func shouldPublishFrame(
        frameSequence: Int?,
        sentSequence: Int?
    ) -> Bool {
        guard let frameSequence else { return false }
        if frameSequence == 0 { return sentSequence == nil }
        return frameSequence == sentSequence
    }

    /// A sequence-less error is process-wide. A sequenced error owns state only
    /// when it matches the request currently in flight.
    nonisolated static func shouldInvalidateFrameForError(
        errorSequence: Int?,
        sentSequence: Int?
    ) -> Bool {
        errorSequence == nil || errorSequence == sentSequence
    }

    private func ingest(_ text: String) {
        diagnosticTail += text
        if diagnosticTail.count > 6000 {
            diagnosticTail = String(diagnosticTail.suffix(6000))
        }
        lineBuffer += text
        while let nl = lineBuffer.firstIndex(of: "\n") {
            let line = String(lineBuffer[..<nl])
            lineBuffer.removeSubrange(...nl)
            handleLine(line.trimmingCharacters(in: .whitespaces))
        }
    }

    private func handleLine(_ line: String) {
        if line.hasPrefix("SERVE_READY") {
            ready = true
            onStatus?(true, "Renderer ready")
            pumpIfIdle()
        } else if line.hasPrefix("SERVE_FRAME") {
            let components = line.split(separator: " ")
            let frameSequence = components.count >= 2 ? Int(components[1]) : nil
            // Parse and bind the acknowledgement before touching imageOut. A
            // mismatched frame may share the same output path with a newer
            // request and must never republish stale pixels.
            guard Self.shouldPublishFrame(
                frameSequence: frameSequence,
                sentSequence: sentSequence
            ) else {
                pumpIfIdle()
                return
            }
            receivedFirstFrame = true
            firstFrameWarning?.cancel()
            firstFrameWarning = nil
            let frameLoaded = loadFrame()
            if !frameLoaded {
                try? FileManager.default.removeItem(atPath: imageOut)
                onFrameInvalidated?("renderer frame was missing or unreadable")
                onStatus?(false, "Renderer error: frame was missing or unreadable")
            }
            let wasReconfig = sentReconfig != nil
            let appliedAtlasTime = sentAtlasTime
            finishSentReconfig()
            sentCamera = nil // free to render the next pose
            sentSequence = nil
            sentAtlasTime = nil
            if frameLoaded && wasReconfig { onReconfigApplied?() }
            if frameLoaded, let appliedAtlasTime {
                onAtlasTimeApplied?(appliedAtlasTime.phase, appliedAtlasTime.fast)
            }
            pumpIfIdle()
        } else if line.hasPrefix("SERVE_ERROR") {
            let components = line.split(separator: " ")
            let errorSequence = components.count >= 2 ? Int(components[1]) : nil
            guard Self.shouldInvalidateFrameForError(
                errorSequence: errorSequence,
                sentSequence: sentSequence
            ) else {
                pumpIfIdle()
                return
            }
            receivedFirstFrame = true
            firstFrameWarning?.cancel()
            firstFrameWarning = nil
            finishSentReconfig()
            sentCamera = nil
            sentSequence = nil
            sentAtlasTime = nil
            try? FileManager.default.removeItem(atPath: imageOut)
            onFrameInvalidated?("renderer request failed")
            let detail = line.dropFirst("SERVE_ERROR".count).trimmingCharacters(in: .whitespaces)
            onStatus?(false, detail.isEmpty ? "Renderer error" : "Renderer error: \(detail)")
            pumpIfIdle()
        }
    }

    private func pumpIfIdle() {
        guard ready, process != nil, sentCamera == nil else { return }
        // An interpreter-only adjustment takes priority and re-renders the last view.
        // "fast" makes the warm renderer answer at its low launch resolution with the
        // drag-grade trace profile; onReconfigApplied then ladder-refines to sharp.
        if let reconfig = pendingReconfig {
            pendingReconfig = nil
            guard reconfig.setupToken == token else {
                removeReconfigFile(reconfig.argvFile)
                pumpIfIdle()
                return
            }
            sentReconfig = reconfig
            sentCamera = "reconfig"
            seq += 1
            sentSequence = seq
            sentAtlasTime = nil
            stdinHandle?.write(Data("reconfig \(reconfig.argvFile) \(seq) fast\n".utf8))
            onStatus?(true, "Adjusting…")
            return
        }
        // Camera interaction wins over animation. Otherwise a continuously
        // replenished 30 Hz atlas request can starve the queued orbit pose and
        // make the preview feel frozen while Play is active. Intermediate pose
        // and time requests are independently coalesced to their newest values.
        if let camera = latestCamera {
            let key = camera.pose + (camera.fast ? " fast" : "")
            guard key != sentCamera else { return }
            latestCamera = nil
            sentCamera = key
            seq += 1
            sentSequence = seq
            sentAtlasTime = nil
            stdinHandle?.write(Data("\(camera.pose) \(seq)\(camera.fast ? " fast" : "")\n".utf8))
            onStatus?(true, "Rendering…")
            return
        }
        if let request = pendingAtlasTime {
            pendingAtlasTime = nil
            sentCamera = "time"
            seq += 1
            sentSequence = seq
            sentAtlasTime = request
            stdinHandle?.write(Data("time \(request.phase) \(seq)\(request.fast ? " fast" : "")\n".utf8))
            onStatus?(true, "Interpolating MRI snapshot…")
        }
    }

    private func loadFrame() -> Bool {
        guard let data = try? Data(contentsOf: URL(fileURLWithPath: imageOut)) else { return false }
        // The warm renderer writes raw P6 PPM (see LauncherModel.previewOutputPath),
        // so decode the bytes directly — no PNG codec, no NSImage(data:) round-trip.
        guard let image = Self.imageFromPPM(data) ?? NSImage(data: data) else { return false }
        onFrame?(image)
        onStatus?(false, "Live")
        return true
    }

    private func cleanupPendingReconfigs() {
        if let pendingReconfig {
            removeReconfigFile(pendingReconfig.argvFile)
            self.pendingReconfig = nil
        }
        if let sentReconfig {
            removeReconfigFile(sentReconfig.argvFile)
            self.sentReconfig = nil
        }
    }

    private func finishSentReconfig() {
        if let sentReconfig {
            removeReconfigFile(sentReconfig.argvFile)
            self.sentReconfig = nil
        }
    }

    private func removeReconfigFile(_ path: String) {
        try? FileManager.default.removeItem(atPath: path)
    }

    private func lastRendererDiagnostic() -> String {
        let lines = diagnosticTail
            .split(whereSeparator: \.isNewline)
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
            .filter { !$0.isEmpty }
        let preferred = lines.last {
            let lower = $0.lowercased()
            return lower.contains("error:") || lower.contains("fatal") || lower.hasPrefix("serve_error")
        }
        return String((preferred ?? lines.last ?? "").suffix(500))
    }

    /// Decode a binary P6 PPM ("P6\n<w> <h>\n<maxval>\n<raw RGB>") into an NSImage by
    /// wrapping the pixel bytes in a 24-bit RGB CGImage. Returns nil if the bytes are
    /// not a P6 PPM (caller falls back to the generic image loader).
    static func imageFromPPM(_ data: Data) -> NSImage? {
        let bytes = [UInt8](data)
        guard bytes.count > 2, bytes[0] == 0x50, bytes[1] == 0x36 else { return nil } // "P6"

        // Parse three ASCII integers (width, height, maxval) separated by whitespace,
        // skipping any `#` comment lines, then a single whitespace byte before pixels.
        var i = 2
        func isSpace(_ b: UInt8) -> Bool { b == 0x20 || b == 0x09 || b == 0x0a || b == 0x0d }
        func nextInt() -> Int? {
            while i < bytes.count {
                if isSpace(bytes[i]) { i += 1; continue }
                if bytes[i] == 0x23 { while i < bytes.count && bytes[i] != 0x0a { i += 1 }; continue } // comment
                break
            }
            var value = 0, digits = 0
            while i < bytes.count, bytes[i] >= 0x30, bytes[i] <= 0x39 {
                value = value * 10 + Int(bytes[i] - 0x30); digits += 1; i += 1
            }
            return digits > 0 ? value : nil
        }
        guard let width = nextInt(), let height = nextInt(), let maxval = nextInt(),
              maxval == 255, width > 0, height > 0 else { return nil }
        i += 1 // single whitespace byte after maxval, before the pixel block

        let pixelCount = width * height * 3
        guard bytes.count - i >= pixelCount else { return nil }
        let pixels = data.subdata(in: i ..< (i + pixelCount))

        guard let provider = CGDataProvider(data: pixels as CFData) else { return nil }
        guard let cg = CGImage(
            width: width, height: height,
            bitsPerComponent: 8, bitsPerPixel: 24, bytesPerRow: width * 3,
            space: CGColorSpace(name: CGColorSpace.sRGB) ?? CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue),
            provider: provider, decode: nil, shouldInterpolate: false,
            intent: .defaultIntent
        ) else { return nil }
        return NSImage(cgImage: cg, size: NSSize(width: width, height: height))
    }
}
