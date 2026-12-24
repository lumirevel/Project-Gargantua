import AppKit
import Combine
import CryptoKit
import Darwin
import SwiftUI
import UniformTypeIdentifiers

@MainActor
final class LauncherModel: ObservableObject {
    let sourceModels: [SourceModelOption]
    let renderIntents: [RenderIntentOption]
    let scienceCertifications: [ScienceCertificationOption]

    // MARK: Black hole / source / observer
    @Published var blackHoleMetric: BlackHoleMetric = .kerr
    @Published var spin = 0.6
    private var sourceDataPaths: [String: String] = [:]
    private var isApplyingSourceDataPath = false
    @Published var selectedSourceID = "canonical-visible-disk-v1" {
        didSet {
            guard selectedSourceID != oldValue else { return }
            stopMRIAnimation(settle: false)
            invalidateRenderedEvidence(reason: "source change")
            invalidateMRIPlaybackCache()
            let previous = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
            if !previous.isEmpty { sourceDataPaths[oldValue] = previous }
            isApplyingSourceDataPath = true
            if let remembered = sourceDataPaths[selectedSourceID] {
                diskHDF5Path = remembered
            } else if let source = sourceModels.first(where: { $0.id == selectedSourceID }),
                      let defaultPath = source.defaultDiskHDF5, !defaultPath.isEmpty {
                diskHDF5Path = defaultPath.hasPrefix("/")
                    ? defaultPath
                    : ProjectPaths.repositoryRoot.appendingPathComponent(defaultPath).path
            } else {
                diskHDF5Path = ""
            }
            isApplyingSourceDataPath = false
            resetMRISemanticPreflightForCurrentSelection()
            scheduleAutomaticMRIPreparationIfNeeded()
            scheduleExternalMRIStackPreparationIfNeeded()
            if selectedSourceID == "mri-shearing-box-disk-v1" {
                setMRITimePhase(mriTimePhase)
            }
        }
    }
    @Published var observerMode: ObserverMode = .eye
    @Published var renderIntentID = "rendered"
    @Published var scienceCertificationID = "off" {
        didSet {
            guard scienceCertificationID != oldValue else { return }
            invalidateRenderedEvidence(reason: "science certification request change")
            previewStatus = scienceCertificationStatusMessage
        }
    }

    // MARK: Final render setup
    @Published var quality: RenderQuality = .preview
    @Published var aspect: OutputAspect = .hd
    @Published var customWidth = 1536
    @Published var customHeight = 864
    @Published var ssaa: RenderSampling = .one
    // Sub-pixel-jitter temporal AA for the final render only (1 = off). The live
    // preview always renders single-sample, so this never slows the warm preview.
    @Published var taaSamples: Int = 1
    @Published var noBuild = true
    @Published var showAdvancedPhysics = false
    @Published var rayBundleMode: RayBundleMode = .off
    @Published var rayBundleJacobianStrength = 1.0
    @Published var rayBundleFootprintClamp = 6.0

    // MARK: Interactive preview (persistent "warm" instance of the real renderer)
    let camera = OrbitCameraController()
    let previewServer = PreviewServer()
    @Published var previewQuality: PreviewQuality = .medium
    @Published var autoPreview = true
    @Published var previewImage: NSImage?
    @Published private(set) var previewFrameSourceID: String?
    @Published var isPreviewRendering = false
    @Published var isPreviewInteracting = false
    @Published var previewStatus = "Drag to change the static viewpoint · scroll to zoom"
    @Published var previewPixelSize = ""
    // Aspect ratio (w/h) of the on-screen preview viewport. The preview renders to
    // THIS shape so it fills the whole viewport edge-to-edge; the final-output
    // aspect is drawn as a white frame overlay rather than by letterboxing the
    // render. Reported by the viewport on resize.
    @Published var previewViewportAspect: Double = 16.0 / 9.0
    // Raw P6 PPM, not PNG: the warm renderer writes each preview frame straight to
    // disk as header + raw RGB bytes (RenderOutputs.writeImage short-circuits the
    // `.ppm` extension), avoiding the per-frame `python3 ppm_to_png.py` / `sips`
    // subprocess that otherwise dominated preview latency. The GUI decodes the raw
    // bytes directly (PreviewServer.loadFrame) instead of PNG-decoding.
    let previewOutputPath = "/private/tmp/gargantua_gui_preview.ppm"
    private let previewServeCmdPrefix = "/private/tmp/gargantua_gui_serve_cmd_"
    private let previewReconfigCmdPrefix = "/private/tmp/gargantua_gui_reconfig_cmd_"
    private var previewActiveSetupToken = ""
    private var previewReconfigGeneration = 0
    private var lastPreviewAdmissionError: String?

    // Progressive refine ladder. After the camera settles the preview climbs a
    // few increasing resolutions (rough -> sharp) instead of jumping straight to
    // full width. Each step is dispatched only after the previous frame arrives,
    // and a step is recognised by the rendered frame's pixel width (not a raw
    // frame counter) so the server's initial launch frame can't desync it.
    private var refineLadderWidths: [Int] = []
    private var ladderStep = 0
    private var ladderActive = false
    private var ladderPendingWidth = 0

    // MARK: Camera interpreter
    @Published var exposureProgram: CameraExposureProgram = .manual
    @Published var exposureGranularity: ExposureControlGranularity = .stops
    @Published var exposureEV = 0.0
    @Published var enableColorGrade = false
    @Published var allowExperimentalCinematicControls = false
    @Published var enableCinematicEffects = false
    @Published var enableDepthOfField = false
    @Published var flareStrength = 0.2
    @Published var diffractionStrength = 0.02
    @Published var fNumber = 4.0
    @Published var iso = 100.0
    @Published var shutter = "1/60"
    @Published var focusDepth = 20.0
    @Published var motionBlurSamples = 1.0
    @Published var motionBlurTimeLapse = 1.0
    @Published var cameraPhotonNoise: CameraPhotonNoiseMode = .auto
    @Published var cameraPhotonScale = 1.0
    @Published var psfSigma = 0.0
    @Published var readNoise = 0.0
    @Published var shotNoise = 0.0

    // MARK: Eye interpreter
    @Published var eyePhotometric: EyePhotometricMode = .auto
    @Published var useEyeND = false
    @Published var eyeND = 4.0
    @Published var useEyeAdaptation = false
    @Published var eyeAdaptation = 2000.0

    // MARK: Output / execution
    // Persistent in-repo location (gitignored data/), so the GRMHD snapshot survives
    // reboots / tmp cleanups instead of vanishing from /private/tmp.
    static var defaultGrmhdSnapshotPath: String {
        ProjectPaths.repositoryRoot.appendingPathComponent("data/grmhd/SANE_a0_torus.out0.05010.h5").path
    }
    @Published var diskHDF5Path = "" {
        didSet {
            guard diskHDF5Path != oldValue else { return }
            invalidateMRIPlaybackCache()
            // selectedSourceID already invalidated the old evidence before it
            // applied the remembered/default path. Avoid a second shutdown and
            // let that source transaction schedule preparation once at its end.
            guard !isApplyingSourceDataPath else { return }
            stopMRIAnimation(settle: false)
            invalidateRenderedEvidence(reason: "disk HDF5 path change")
            resetMRISemanticPreflightForCurrentSelection()
            scheduleExternalMRIStackPreparationIfNeeded()
        }
    }
    @Published var isPreparingMRIData = false
    @Published private(set) var mriSemanticPreflightState: MRISemanticPreflightState = .notApplicable
    @Published var mriTimePhase = 0.0
    @Published var mriActivityLevel = 0.0
    @Published var mriOrbit = 0.0
    @Published var isMRIAnimating = false
    private var mriPlaybackCacheKey: String?
    private var mriPlaybackCache: MRIAtlasPlaybackDescriptor?
    private var mriSingleAtlasPath: String?
    private var mriValidatedSourceBinding: MRIValidatedSourceBinding?
    private var mriArtifactAdmission: MRIArtifactAdmissionFingerprint?
    private var mriCommandCurrentSourceSHA256: String?
    private var mriPreflightGeneration = 0
    private var mriCommandAdmissionInFlight = false
    private var mriArtifactMonitorTimer: Timer?
    private var mriAnimationTimer: Timer?
    private var mriAnimationStartUptime = 0.0
    private var mriAnimationStartPhase = 0.0
    private let mriAnimationCyclesPerSecond = 0.15
    private var mriSettleTargetPhase: Double?
    @Published var outputPath = "/private/tmp/gargantua_gui_render.png"

    // MARK: Composer (scene-file structure) vs Classic (run_pipeline catalog)

    @Published var workflow: LauncherWorkflow = .composer {
        didSet {
            guard workflow != oldValue else { return }
            if workflow == .composer { applyComposerCamera() }
        }
    }
    /// True when the composer drives renders and the preview.
    var sceneModeEnabled: Bool { workflow == .composer }

    @Published var composer = ComposerState()
    /// The scene's exact camera strings; nil once the viewpoint is moved.
    private var composerExactCamera: ComposerCamera?
    private var composerExactCameraGeneration: UInt64 = 0
    private var composerMatterCache: [String: [String]] = [:]
    @Published var sceneMRILibraryPath = ProcessInfo.processInfo.environment["BH_MRI_V2_LIBRARY"]
        ?? (NSHomeDirectory() + "/bh_toolchain/mri_work/formal_time_v2/lib.bin")
    @Published var sceneSkyCatalogPath = ProcessInfo.processInfo.environment["BH_SKY_CATALOG"]
        ?? (NSHomeDirectory() + "/bh_toolchain/catalogs/sky_star_catalog_v1/hipparcos_galactic_n64.bin")
    let sceneFiles = RenderCommandPlanner.availableSceneFiles()
    private(set) lazy var composerMatters: [ComposerMatter] = ComposerMatter.catalog(manifestSources: sourceModels)

    var composerMatter: ComposerMatter? { composerMatters.first { $0.id == composer.matterID } }

    /// The Release renderer run_scene.sh builds and runs.
    var sceneRendererPath: String {
        let dd = ProcessInfo.processInfo.environment["BH_DERIVED_DATA_PATH"] ?? "/tmp/BlackholeDD_rebuild"
        return dd + "/Build/Products/Release/Blackhole"
    }

    /// Runs the renderer's scene expansion (`--scene FILE --print-scene-args`).
    private func expandScene(_ path: String) -> (tokens: [String]?, error: String?) {
        let binary = sceneRendererPath
        guard FileManager.default.isExecutableFile(atPath: binary) else {
            return (nil, "The composer needs the Release renderer; build it once (Render builds it, or run tools/GargantuaLauncher/run_scene.sh --build) — \(binary)")
        }
        guard FileManager.default.fileExists(atPath: path) else {
            return (nil, "Scene file not found: \(path)")
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: binary)
        process.arguments = ["--scene", path, "--print-scene-args"]
        process.currentDirectoryURL = ProjectPaths.repositoryRoot
        var env = ProcessInfo.processInfo.environment
        env["BH_MRI_V2_LIBRARY"] = sceneMRILibraryPath
        env["BH_PROJECT_ROOT"] = ProjectPaths.repositoryRoot.path
        process.environment = env
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = pipe
        do { try process.run() } catch {
            return (nil, "Scene expansion failed: \(error.localizedDescription)")
        }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        let text = String(data: data, encoding: .utf8) ?? ""
        guard process.terminationStatus == 0 else {
            return (nil, "Scene expansion failed: \(text.suffix(400))")
        }
        let line = text.split(separator: "\n").last(where: { $0.hasPrefix("--") }).map(String.init) ?? ""
        return (RenderCommandPlanner.shellSplit(line), nil)
    }

    private func absolute(_ repoPath: String) -> String {
        repoPath.hasPrefix("/") ? repoPath : ProjectPaths.repositoryRoot.appendingPathComponent(repoPath).path
    }

    /// The matter preset's own flags (composer-owned keys removed) plus the
    /// flags run_pipeline adds for that source.
    func composerMatterFlags() -> (flags: [String]?, error: String?) {
        guard let matter = composerMatter else { return (nil, "unknown matter model") }
        let key = matter.id + "|" + sceneMRILibraryPath
        if let cached = composerMatterCache[key] { return (cached, nil) }
        let expanded = expandScene(absolute(matter.presetPath))
        guard let tokens = expanded.tokens else { return (nil, expanded.error) }
        let flags = Composer.notOwned(tokens) + matter.extraFlags
        composerMatterCache[key] = flags
        return (flags, nil)
    }

    /// The observer position: the scene's exact strings until the viewpoint
    /// is moved, then the preview camera.
    var composerCamera: ComposerCamera {
        if let exact = composerExactCamera, camera.generation == composerExactCameraGeneration {
            return exact
        }
        let eye = camera.state.eye
        func f(_ v: Double) -> String { String(format: "%.6g", v) }
        return ComposerCamera(
            camX: f(Double(eye.x)), camY: f(Double(eye.y)), camZ: f(Double(eye.z)),
            fov: f(Double(camera.state.fov)), roll: f(Double(camera.state.roll) * 180 / .pi)
        )
    }

    /// Physics + observer + interpreter + matter flags (no output flags).
    func composerSceneFlags() -> (flags: [String]?, error: String?) {
        composerSceneFlags(for: composer)
    }

    private func composerSceneFlags(for state: ComposerState) -> (flags: [String]?, error: String?) {
        let matter = composerMatterFlags()
        guard let matterFlags = matter.flags else { return (nil, matter.error) }
        return (Composer.sceneFlags(state, matter: composerMatter, camera: composerCamera,
                                    skyCatalog: sceneSkyCatalogPath)
                + matterFlags + state.carriedFlags, nil)
    }

    /// The composition the warm preview shows: one still frame.
    private var composerPreviewState: ComposerState {
        var s = composer
        s.format = .png8
        return s
    }

    var composerAdmissionError: String? {
        Composer.admissionError(composer, matter: composerMatter, libraryPath: sceneMRILibraryPath,
                                skyCatalog: sceneSkyCatalogPath, outputPath: outputPath,
                                matterError: composerMatterFlags().error)
    }

    var scenePlan: RenderCommandPlan {
        let (w, h) = composer.outputSize
        let ss = max(1, composer.supersample)
        let estimate = RenderCommandPlanner.sceneProgressEstimate(width: w, height: h, supersample: ss, build: !noBuild)
        func reject(_ reason: String) -> RenderCommandPlan {
            RenderCommandPlan(executablePath: RenderCommandPlanner.sceneScriptPath,
                              repositoryRoot: ProjectPaths.repositoryRoot, arguments: [],
                              outputPath: outputPath, progressEstimate: estimate, admissionError: reason)
        }
        if let error = composerAdmissionError { return reject(error) }
        guard let flags = composerSceneFlags().flags else { return reject("matter flags unavailable") }
        var args: [String] = []
        if !noBuild { args.append("--build") }
        args += ["--mri-library", sceneMRILibraryPath, "--"]
        args += flags + Composer.sizeFlags(composer) + Composer.formatFlags(composer, outputPath: outputPath)
        var plan = RenderCommandPlan(executablePath: RenderCommandPlanner.sceneScriptPath,
                                     repositoryRoot: ProjectPaths.repositoryRoot, arguments: args,
                                     outputPath: outputPath, progressEstimate: estimate)
        plan.sweepFrames = composer.format.isVideo ? Composer.videoFrameCount(composer) : nil
        return plan
    }

    /// A composition without a scene file: an analytic disk, the renderer's
    /// default viewpoint and plain defaults everywhere else.
    func startBlankComposition() {
        var s = ComposerState()
        s.baseScene = nil
        s.matterID = "canonical-visible-disk-v1"
        s.diskTime = 0
        composer = s
        composerExactCamera = nil
        camera.reset()
        objectWillChange.send()
    }

    /// The source preset in the scene's extends chain. A scene saved by the
    /// composer has no chain: there it is the preset whose flags it carries.
    private func composerMatter(ofScene path: String, tokens: [String]) -> ComposerMatter? {
        let chain = Composer.extendsChain(path)
        if let named = composerMatters.first(where: { chain.contains(($0.presetPath as NSString).lastPathComponent) }) {
            return named
        }
        let flags = Composer.flagValues(tokens)
        return composerMatters.first { matter in
            guard let preset = expandScene(absolute(matter.presetPath)).tokens else { return false }
            return Composer.flagValues(Composer.notOwned(preset) + matter.extraFlags)
                .allSatisfy { flags[$0.key] == $0.value }
        }
    }

    /// Fills the composer fields from a scene file's expanded flags.
    func loadComposerScene(_ repoPath: String) {
        let path = absolute(repoPath)
        let expanded = expandScene(path)
        guard let tokens = expanded.tokens else {
            previewStatus = expanded.error ?? "scene expansion failed"
            return
        }
        guard let matter = composerMatter(ofScene: path, tokens: tokens) else {
            previewStatus = "\(repoPath) uses a disk the composer does not have; render it with run_scene.sh --scene"
            return
        }
        var s = ComposerState()
        s.baseScene = repoPath
        var v: [String: [String]] = [:]
        for g in Composer.groups(tokens) where v[g.flag] == nil { v[g.flag] = g.values }
        func one(_ f: String) -> String? { v[f]?.first }
        s.matterID = matter.id
        s.metric = one("--metric") ?? "kerr"
        s.spin = one("--spin").flatMap(Double.init) ?? s.spin
        s.rcp = one("--rcp") ?? ""
        s.diskTime = one("--disk-time").flatMap(Double.init) ?? 0
        switch one("--presentation-mode")?.lowercased() {
        case "eye", "human", "experience", "observational": s.presentation = .eye
        case "scientific", "science", "master": s.presentation = .scientific
        default: s.presentation = .cinema
        }
        s.look = one("--look").flatMap(ComposerLook.from) ?? .hdrRichBloom
        switch one("--exposure-mode")?.lowercased() {
        case "fixed": s.exposure = .fixed
        case "photographic", "photo", "camera", "manual-camera": s.exposure = .manual
        default: s.exposure = .auto
        }
        if let f = one("--camera-f-number") { s.camera.fNumber = f }
        if let t = one("--camera-shutter") { s.camera.shutter = t }
        if let i = one("--camera-iso") { s.camera.iso = i }
        s.camera.nd = one("--camera-nd") ?? "0"
        if let e = one("--exposure") { s.exposureValue = e }
        s.bloomRadius = one("--camera-bloom-radius").flatMap(Double.init)
        s.diffractionOff = one("--camera-diffraction").flatMap(Double.init) == 0
        switch one("--background")?.lowercased() {
        case "stars": s.sky = .catalogDisplay
        case "sky-absolute": s.sky = .skyAbsolute
        default: s.sky = .off
        }
        s.skyGain = one("--sky-catalog-gain").flatMap(Double.init) ?? 20
        let ds = max(1, one("--downsample").flatMap(Int.init) ?? 1)
        let w = (one("--width").flatMap(Int.init) ?? 1920 * ds) / ds
        let h = (one("--height").flatMap(Int.init) ?? 1080 * ds) / ds
        s.resolution = ComposerResolution.matching(w, h)
        s.customWidth = w
        s.customHeight = h
        s.supersample = [1, 2, 4].contains(ds) ? ds : 2
        s.format = v["--disk-time-sweep"] != nil ? (composer.format.isVideo ? composer.format : .videoSDR)
            : (composer.format.isVideo ? .png8 : composer.format)
        // Scene flags that belong neither to the fields nor to the matter preset.
        if let presetTokens = expandScene(absolute(matter.presetPath)).tokens {
            let presetFlags = Set(Composer.groups(presetTokens).map(\.flag))
            s.sceneExtraFlags = Composer.groups(Composer.notOwned(tokens))
                .filter { !presetFlags.contains($0.flag) }
                .flatMap { [$0.flag] + $0.values }
        }
        composer = s
        if let x = one("--camX"), let y = one("--camY"), let z = one("--camZ") {
            // A scene without --roll gets its preset's default roll (-18 deg for
            // the default preset); the preview must show that same roll.
            let roll = one("--roll") ?? Composer.fmt(Composer.presetDefaultRoll(one("--preset")))
            setCamera(x: x, y: y, z: z, fov: one("--fov") ?? "58", roll: roll)
        }
    }

    private func setCamera(x: String, y: String, z: String, fov: String, roll: String) {
        guard let cx = Double(x), let cy = Double(y), let cz = Double(z) else { return }
        let r = (cx * cx + cy * cy + cz * cz).squareRoot()
        guard r > 0 else { return }
        camera.setRadius(r)
        camera.setAzimuthDegrees(atan2(cx, cy) * 180 / .pi)
        camera.setElevationDegrees(asin(cz / r) * 180 / .pi)
        camera.setFov(Double(fov) ?? 58)
        camera.setRoll(Double(roll) ?? 0)
        composerExactCamera = ComposerCamera(camX: x, camY: y, camZ: z, fov: fov, roll: roll)
        composerExactCameraGeneration = camera.generation
        objectWillChange.send()
    }

    /// Returns the viewpoint to the loaded scene's camera.
    func applyComposerCamera() {
        guard let exact = composerExactCamera else { return }
        setCamera(x: exact.camX, y: exact.camY, z: exact.camZ, fov: exact.fov, roll: exact.roll)
    }

    /// Writes the composition as a self-contained scene file.
    func saveComposerScene(to url: URL) -> String? {
        guard let matter = composerMatter else { return "unknown matter model" }
        let name = url.deletingPathExtension().lastPathComponent
        let doc = Composer.sceneDocument(name: name, composer, matter: matter, camera: composerCamera)
        do {
            let data = try JSONSerialization.data(withJSONObject: doc, options: [.prettyPrinted, .sortedKeys])
            try data.write(to: url, options: .atomic)
            return nil
        } catch {
            return error.localizedDescription
        }
    }

    // MARK: Composer preview

    /// The warm-serve argv: the composition without its output flags.
    private func scenePreviewCommand() -> PreviewCommandResult {
        let state = composerPreviewState
        if let error = Composer.admissionError(state, matter: composerMatter, libraryPath: sceneMRILibraryPath,
                                               skyCatalog: sceneSkyCatalogPath, outputPath: "preview.png",
                                               matterError: composerMatterFlags().error) {
            return PreviewCommandResult(command: nil, diagnostic: error)
        }
        let built = composerSceneFlags(for: state)
        guard let flags = built.flags else {
            return PreviewCommandResult(command: nil, diagnostic: built.error ?? "matter flags unavailable")
        }
        let launch = previewSize(width: previewQuality.fastWidth)
        let command = [sceneRendererPath,
                       "--output", "/private/tmp/gargantua_gui_serve_collisions.bin",
                       "--image-out", previewOutputPath]
            + flags
            + ["--width", String(launch.width), "--height", String(launch.height)]
        return PreviewCommandResult(command: command, diagnostic: "")
    }

    /// Video file a composer video render writes next to the output PNG.
    var sceneVideoPath: String? {
        composer.format.isVideo ? (outputPath as NSString).deletingPathExtension + ".mp4" : nil
    }
    @Published var logText = "Ready."
    @Published var progressFraction = 0.0
    @Published var progressLabel = "Ready"
    @Published var progressWorkLabel = ""
    @Published var resultImage: NSImage?
    @Published private(set) var resultFrameSourceID: String?
    @Published private(set) var resultFrameInputProvenance: String?
    @Published var resultStatus = "No final render loaded."
    @Published var isRunning = false

    private var runningProcess: Process?
    private var runningReadHandle: FileHandle?
    private var runningRenderSourceID: String?
    private var runningRenderInputProvenance: String?

    init() {
        let manifest = LauncherOptionsManifest.load()
        self.sourceModels = manifest.sourceModels
        self.renderIntents = manifest.renderIntents
        let certifications = manifest.scienceCertifications ?? []
        self.scienceCertifications =
            certifications.contains(where: { $0.id == "off" })
            && certifications.contains(where: { $0.id == "paper-grade-scoped" })
                ? certifications
                : ScienceCertificationOption.launcherDefaults
        refreshResult()
        previewServer.onFrame = { [weak self] image in
            guard let self else { return }
            self.previewImage = image
            self.previewFrameSourceID = self.selectedSourceID
            self.advanceLadder(renderedWidth: Self.pixelWidth(of: image))
        }
        previewServer.onFrameInvalidated = { [weak self] reason in
            guard let self else { return }
            self.stopMRIAnimation(settle: false)
            self.invalidatePreviewFrameEvidence()
            self.appendLog("Preview evidence invalidated: \(reason)")
        }
        previewServer.onStatus = { [weak self] rendering, status in
            guard let self else { return }
            let previousStatus = self.previewStatus
            self.isPreviewRendering = rendering
            self.previewStatus = status
            let normalized = status.lowercased()
            if !rendering,
               status != previousStatus,
               (normalized.contains("failed") ||
                normalized.contains("error") ||
                normalized.contains("stale")) {
                self.appendLog("Preview: \(status)")
            }
        }
        // A reconfig answers instantly at the fast (drag-grade) resolution/profile;
        // climb the resolution ladder right after so the adjusted view sharpens to
        // the exact final-render integrator.
        previewServer.onReconfigApplied = { [weak self] in
            self?.refinePreview()
        }
        previewServer.onAtlasTimeApplied = { [weak self] phase, fast in
            guard let self,
                  !fast,
                  let target = self.mriSettleTargetPhase,
                  abs(target - phase) <= 1.0e-12 else { return }
            self.mriSettleTargetPhase = nil
            self.refinePreview()
        }
    }

    var selectedSource: SourceModelOption {
        sourceModels.first { $0.id == selectedSourceID } ?? sourceModels[0]
    }

    /// A rendered frame is evidence for one source/setup only. Drop both live
    /// and final-image evidence synchronously when the source changes, before
    /// preparation or renderer relaunch can fail. The output file is retained,
    /// but without source-bound provenance it is not displayed as the newly
    /// selected source. Shutting down also advances PreviewServer's generation,
    /// so a late frame from the old source cannot repopulate the UI.
    private func invalidatePreviewFrameEvidence() {
        previewImage = nil
        previewFrameSourceID = nil
        previewPixelSize = ""
        ladderActive = false
        refineLadderWidths.removeAll(keepingCapacity: true)
        ladderStep = 0
        ladderPendingWidth = 0
        try? FileManager.default.removeItem(atPath: previewOutputPath)
    }

    private func invalidateRenderedEvidence(reason: String) {
        invalidatePreviewFrameEvidence()
        resultImage = nil
        resultFrameSourceID = nil
        resultFrameInputProvenance = nil
        resultStatus = "Previous final render hidden after \(reason); output file retained. Render the selected input to establish provenance."
        previewActiveSetupToken = ""
        previewReconfigGeneration += 1
        previewServer.shutdown()
    }

    /// Minimum source-data identity required to decide whether an asynchronous
    /// final render still belongs to the currently selected input. In
    /// particular, source ID alone is insufficient when the user replaces an
    /// HDF5 file without changing the MRI source menu item.
    private var renderInputProvenance: String {
        let hdf5 = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
        let binding = mriValidatedSourceBinding
        let artifact = mriArtifactAdmission
        let currentStamp = resolvedSourceDataPath.flatMap {
            ProjectPaths.mriSourceFileStamp(path: $0)
        }
        return [
            selectedSourceID,
            scienceCertificationID,
            hdf5,
            binding?.path ?? "",
            binding?.sourceSHA256 ?? "",
            binding?.runIdentitySHA256 ?? "",
            currentStamp.map(String.init(describing:)) ?? "",
            artifact?.token ?? "",
            artifact?.atlas.path ?? "",
            artifact?.atlas.sha256 ?? "",
            artifact.map { String(describing: $0.atlas.stamp) } ?? "",
            artifact?.manifest?.path ?? "",
            artifact?.manifest?.sha256 ?? "",
            artifact?.manifest.map { String(describing: $0.stamp) } ?? "",
            artifact?.atlasBuilder.sha256 ?? "",
            artifact?.stackBuilder.sha256 ?? "",
            artifact?.identityValidator.sha256 ?? "",
        ].joined(separator: "|")
    }

    var selectedIntent: RenderIntentOption? {
        renderIntents.first { $0.id == renderIntentID }
    }

    var selectedScienceCertification: ScienceCertificationOption {
        scienceCertifications.first { $0.id == scienceCertificationID }
            ?? ScienceCertificationOption.launcherDefaults[1]
    }

    var scienceCertificationStatusMessage: String {
        let certification = selectedScienceCertification
        let blocker = certification.blocker.map { " \($0)" } ?? ""
        return "Science certification \(certification.title): ledger \(certification.ledgerStatus). \(certification.summary)\(blocker)"
    }

    var isCameraMode: Bool { observerMode == .camera }
    var isRawLikeCamera: Bool { isCameraMode && renderIntentID == "raw-like" }
    var isCameraAdjustmentEnabled: Bool { isCameraMode && renderIntentID != "raw-like" }
    var selectedSourceRequiresDiskHDF5: Bool { selectedSource.requiresDiskHDF5 ?? false }
    var resolvedSourceDataPath: String? {
        ProjectPaths.resolvedSourceDataPath(for: selectedSource, explicitPath: diskHDF5Path)
    }
    private var requestedMRIStackSourcePath: String? {
        let explicit = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
        return explicit.isEmpty ? resolvedSourceDataPath : explicit
    }
    private func invalidateMRIPlaybackCache() {
        mriPreflightGeneration &+= 1
        mriArtifactMonitorTimer?.invalidate()
        mriArtifactMonitorTimer = nil
        mriPlaybackCacheKey = nil
        mriPlaybackCache = nil
        mriSingleAtlasPath = nil
        mriValidatedSourceBinding = nil
        mriArtifactAdmission = nil
        mriCommandCurrentSourceSHA256 = nil
    }
    private func resetMRISemanticPreflightForCurrentSelection() {
        guard selectedSourceID == "mri-shearing-box-disk-v1" else {
            mriSemanticPreflightState = .notApplicable
            return
        }
        let explicit = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !explicit.isEmpty else {
            mriSemanticPreflightState = .notApplicable
            return
        }
        let candidate = (explicit.hasPrefix("/")
            ? URL(fileURLWithPath: explicit)
            : ProjectPaths.repositoryRoot.appendingPathComponent(explicit))
            .standardizedFileURL.resolvingSymlinksInPath().path
        guard !ProjectPaths.isBundledMRISnapshot(candidate) else {
            mriSemanticPreflightState = .notApplicable
            return
        }
        guard ProjectPaths.isSupportedMRIHDF5Path(candidate) else {
            mriSemanticPreflightState = .invalid(
                path: candidate,
                reason: "MRI source must be a .h5, .hdf5, or .athdf file."
            )
            return
        }
        guard FileManager.default.isReadableFile(atPath: candidate) else {
            mriSemanticPreflightState = .invalid(
                path: candidate,
                reason: "Selected MRI HDF5 does not exist or is not readable."
            )
            return
        }
        mriSemanticPreflightState = .preflighting(path: candidate)
    }
    private func mriPreflightAllowsRender(path: String) -> Bool {
        let selected = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath().path
        guard let artifactAdmission = mriArtifactAdmission,
              ProjectPaths.mriArtifactAdmissionIsCurrent(
                artifactAdmission
              ) else { return false }
        switch mriSemanticPreflightState {
        case .validSingle(let validated, _), .validStack(let validated):
            return validated.path == selected
                && ProjectPaths.mriSourceFileStamp(path: selected)
                    == validated.stamp
                && mriCommandCurrentSourceSHA256
                    == validated.sourceSHA256
        case .notApplicable, .preflighting, .invalid:
            return false
        }
    }
    private func preparedMRIPlayback() -> MRIAtlasPlaybackDescriptor? {
        let key = [selectedSourceID, requestedMRIStackSourcePath ?? ""].joined(separator: "|")
        return mriPlaybackCacheKey == key ? mriPlaybackCache : nil
    }
    @discardableResult
    private func installMRIAdmission(
        binding: MRIValidatedSourceBinding,
        playback: MRIAtlasPlaybackDescriptor?,
        singleAtlas: String?,
        artifactAdmission: MRIArtifactAdmissionFingerprint,
        singleDetail: String = "No compatible temporal stack is currently available."
    ) -> Bool {
        let canonicalSingleAtlas = singleAtlas.map {
            URL(fileURLWithPath: $0).standardizedFileURL
                .resolvingSymlinksInPath().path
        }
        let artifactMatchesSelection: Bool
        if let playback {
            artifactMatchesSelection =
                playback.artifactAdmission == artifactAdmission
                && artifactAdmission.atlas.path == URL(
                    fileURLWithPath: playback.firstFrame
                ).standardizedFileURL.resolvingSymlinksInPath().path
                && artifactAdmission.manifest?.path == URL(
                    fileURLWithPath: playback.manifest
                ).standardizedFileURL.resolvingSymlinksInPath().path
        } else {
            artifactMatchesSelection =
                canonicalSingleAtlas == artifactAdmission.atlas.path
                && artifactAdmission.manifest == nil
        }
        guard artifactMatchesSelection,
              ProjectPaths.mriArtifactAdmissionIsCurrent(
                artifactAdmission
              ) else {
            rejectStaleMRIArtifactAdmission(
                reason: "MRI atlas/manifest/builder evidence changed during admission"
            )
            return false
        }
        if let previous = mriArtifactAdmission,
           previous.token != artifactAdmission.token {
            stopMRIAnimation(settle: false)
            invalidateRenderedEvidence(reason: "MRI artifact replacement")
        }
        mriValidatedSourceBinding = binding
        mriArtifactAdmission = artifactAdmission
        mriCommandCurrentSourceSHA256 = binding.sourceSHA256
        mriPlaybackCacheKey = [
            selectedSourceID,
            requestedMRIStackSourcePath ?? "",
        ].joined(separator: "|")
        mriPlaybackCache = playback
        mriSingleAtlasPath = singleAtlas
        if playback != nil {
            mriSemanticPreflightState = .validStack(binding: binding)
        } else {
            mriSemanticPreflightState = .validSingle(
                binding: binding,
                detail: singleDetail
            )
        }
        startMRIArtifactAdmissionMonitor(for: artifactAdmission)
        return true
    }
    private func startMRIArtifactAdmissionMonitor(
        for artifactAdmission: MRIArtifactAdmissionFingerprint
    ) {
        mriArtifactMonitorTimer?.invalidate()
        let expectedToken = artifactAdmission.token
        let timer = Timer(timeInterval: 1.0, repeats: true) { [weak self] _ in
            let model = self
            Task { @MainActor [model] in
                guard let model,
                      model.selectedSourceID == "mri-shearing-box-disk-v1",
                      model.mriArtifactAdmission?.token == expectedToken,
                      let current = model.mriArtifactAdmission else { return }
                guard ProjectPaths.mriArtifactAdmissionIsCurrent(
                    current
                ) else {
                    model.rejectStaleMRIArtifactAdmission(
                        reason: "MRI atlas/manifest/dependent artifact or active builder changed"
                    )
                    return
                }
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        mriArtifactMonitorTimer = timer
    }
    private func rejectStaleMRIArtifactAdmission(reason: String) {
        stopMRIAnimation(settle: false)
        invalidateRenderedEvidence(reason: reason)
        invalidateMRIPlaybackCache()
        resetMRISemanticPreflightForCurrentSelection()
        let message =
            "\(reason); Render/Play are disabled and the active builder will re-prepare a fresh content-addressed atlas."
        previewStatus = message
        appendLog(message)
        scheduleAutomaticMRIPreparationIfNeeded()
        scheduleExternalMRIStackPreparationIfNeeded()
    }
    private var mriCommandSourceBinding: MRICommandSourceBinding? {
        guard selectedSourceID == "mri-shearing-box-disk-v1",
              let selected = resolvedSourceDataPath,
              let validated = mriValidatedSourceBinding,
              validated.path == URL(fileURLWithPath: selected)
                .standardizedFileURL.resolvingSymlinksInPath().path,
              ProjectPaths.mriSourceFileStamp(path: selected)
                == validated.stamp,
              mriCommandCurrentSourceSHA256
                == validated.sourceSHA256,
              let artifactAdmission = mriArtifactAdmission,
              ProjectPaths.mriArtifactAdmissionIsCurrent(
                artifactAdmission
              ) else { return nil }
        let playback = preparedMRIPlayback()
        let bootstrap = ProjectPaths.isBundledMRISnapshot(validated.path)
        let firstFrame = playback?.firstFrame ?? mriSingleAtlasPath
        return MRICommandSourceBinding(
            selectedSourcePath: validated.path,
            validatedSourceSHA256: validated.sourceSHA256,
            currentSourceSHA256: validated.sourceSHA256,
            runIdentitySHA256: bootstrap
                ? nil
                : validated.runIdentitySHA256,
            atlasFirstFrame: firstFrame,
            atlasManifest: playback?.manifest,
            trustedBootstrap: bootstrap,
            validatedArtifactFingerprint: artifactAdmission.token,
            currentArtifactFingerprint: artifactAdmission.token
        )
    }
    var sourceDataReady: Bool {
        if !selectedSourceRequiresDiskHDF5 { return true }
        guard selectedSourceID == "mri-shearing-box-disk-v1" else {
            return resolvedSourceDataPath != nil
        }
        guard let path = resolvedSourceDataPath,
              mriPreflightAllowsRender(path: path) else { return false }
        if ProjectPaths.isBundledMRISnapshot(path) {
            return preparedMRIPlayback() != nil
        }
        return preparedMRIPlayback() != nil
            || (mriSingleAtlasPath.map {
                FileManager.default.isReadableFile(atPath: $0)
            } ?? false)
    }
    var sourceDataStatus: String {
        if selectedSourceID == "mri-shearing-box-disk-v1",
           sourceDataReady,
           let stack = preparedMRIPlayback() {
            if stack.rendersTemporalRadiance {
                return "MRI Play — radiative T_eff playback: certified external HDF5 photosphere/T_eff (\(stack.temperatureUnits ?? "declared units")); every frame is path/SHA/builder-bound; no global morphology is inferred (hash-bound temporal atlas): \(URL(fileURLWithPath: stack.manifest).deletingLastPathComponent().lastPathComponent)"
            }
            return "MRI Play — diagnostic statistics only change with time; image morphology and analytic NT T_eff stay fixed (axisymmetric-local-moments-v1; non-radiative/bootstrap; scientificPromotion=false): \(URL(fileURLWithPath: stack.manifest).deletingLastPathComponent().lastPathComponent)"
        }
        if selectedSourceID == "mri-shearing-box-disk-v1" {
            switch mriSemanticPreflightState {
            case .preflighting(let path):
                return "Validating MRI HDF5 semantics before Render/Play: required activity or Bx/By fields, finite positive stress, and source declarations — \(URL(fileURLWithPath: path).lastPathComponent)"
            case .validSingle(let binding, let detail):
                guard mriPreflightAllowsRender(path: binding.path) else {
                    return "MRI source changed after semantic preflight; Render/Play are disabled until path/SHA/run identity are revalidated."
                }
                return "MRI single snapshot validated into a content-addressed atlas; Render enabled. Play remains disabled until at least two compatible, orbit-ordered snapshots form a hash-bound stack — \(URL(fileURLWithPath: binding.path).lastPathComponent), SHA \(binding.sourceSHA256.prefix(12)), run \(binding.runIdentitySHA256.prefix(12)). \(detail)"
            case .validStack(let binding):
                guard mriPreflightAllowsRender(path: binding.path) else {
                    return "MRI source changed after stack preflight; Render/Play are disabled until path/SHA/run identity are revalidated."
                }
                return "MRI temporal stack passed semantic and hash validation."
            case .invalid(let path, let reason):
                return "MRI HDF5 rejected — \(URL(fileURLWithPath: path).lastPathComponent): \(reason)"
            case .notApplicable:
                break
            }
        }
        if selectedSourceID == "mri-shearing-box-disk-v1",
           let path = resolvedSourceDataPath,
           ProjectPaths.isBundledMRISnapshot(path),
           !sourceDataReady {
            return "Bundled MRI HDF5 validation/automatic rebuild pending; bootstrap has no radiative Teff and supplies axisymmetric diagnostic moments only; no global morphology; scientificPromotion=false."
        }
        if let path = resolvedSourceDataPath {
            if selectedSourceID == "mri-shearing-box-disk-v1" {
                return "MRI HDF5 is readable but has not completed semantic preflight; Render and Play remain disabled: \(URL(fileURLWithPath: path).lastPathComponent)"
            }
            return "Ready: \(URL(fileURLWithPath: path).lastPathComponent)"
        }
        if selectedSourceID == "mri-shearing-box-disk-v1" {
            return "Needs a real shearing-box .h5/.hdf5/.athdf snapshot in data/mri or a selected file."
        }
        return "Required source snapshot is missing."
    }
    var hasMRIAtlasStack: Bool {
        selectedSourceID == "mri-shearing-box-disk-v1"
            && sourceDataReady
            && preparedMRIPlayback() != nil
    }
    var mriPlaybackRendersTemporalRadiance: Bool {
        sourceDataReady && preparedMRIPlayback()?.rendersTemporalRadiance == true
    }
    var mriPlaybackModeLabel: String {
        mriPlaybackRendersTemporalRadiance
            ? "Radiative T_eff playback — certified external HDF5 frames"
            : "Diagnostic playback — statistics change; image morphology / NT T_eff fixed"
    }

    var outputSize: (width: Int, height: Int) {
        aspect.size(customWidth: customWidth, customHeight: customHeight)
    }

    var commandPlan: RenderCommandPlan {
        sceneModeEnabled ? scenePlan : RenderCommandPlanner.plan(for: commandInputs(noBuild: noBuild))
    }
    var commandPreview: String { commandPlan.commandPreview }
    var renderAdmissionReady: Bool {
        if sceneModeEnabled { return scenePlan.admissionError == nil }
        return sourceDataReady
            && RenderCommandPlanner.preflightAdmissionError(
                for: commandInputs(noBuild: true),
                interactivePreview: false
            ) == nil
    }

    /// Path to the cached Release binary the pipeline reuses with `--no-build`.
    static var blackholeBinaryPath: String {
        let dd = ProcessInfo.processInfo.environment["BH_DERIVED_DATA_PATH"] ?? "/tmp/BlackholeDD_rebuild"
        return "\(dd)/Build/Products/Release/Blackhole"
    }

    static var previewFastBlackholeBinaryPath: String {
        let derivedData = ProjectPaths.previewRendererDerivedDataPath()
        return "\(derivedData)/Build/Products/PreviewRelease/Blackhole"
    }

    /// A merely existing cached renderer may predate the atlas-time protocol.
    /// Rebuild whenever renderer/Metal sources are newer, otherwise an old
    /// `--serve` process cannot safely execute MRI Play.
    static var blackholeBinaryIsCurrent: Bool {
        binaryIsCurrent(path: blackholeBinaryPath, requiredMathMode: "safe-precise")
    }

    static var previewFastBlackholeBinaryIsCurrent: Bool {
        binaryIsCurrent(
            path: previewFastBlackholeBinaryPath,
            requiredMathMode: "fast-preview-non-scientific"
        )
    }

    nonisolated static func effectiveFinalNoBuild(
        requested: Bool,
        rendererCurrent: Bool
    ) -> Bool {
        requested && rendererCurrent
    }

    private static func binaryIsCurrent(path: String, requiredMathMode: String) -> Bool {
        struct BuildContract: Decodable {
            let schema: String
            let packedABIValidated: Bool
            let productPairManifestSchema: String
            let productPairManifestFileName: String
            let productPairManifestSHA256: String
            let executableFileName: String
            let executableSHA256: String
            let productPairPolicy: String
            let metalMathMode: String
            let atlasStackProtocol: String
            let serveTimeProtocol: String
            let metalLibraryLoadPolicy: String
            let metalLibraryFileName: String
            let metalLibrarySHA256: String
            let sourceSelection: String
            let sourceFileCount: Int
            let sourceAggregateSHA256: String
        }

        struct ProductPairManifest: Decodable {
            let schema: String
            let executableFileName: String
            let executableSHA256: String
            let metalLibraryFileName: String
            let metalLibrarySHA256: String
            let metalLibraryLoadPolicy: String
            let productPairPolicy: String
            let metalMathMode: String
            let atlasStackProtocol: String
            let serveTimeProtocol: String
            let sourceSelection: String
            let sourceFileCount: Int
            let sourceAggregateSHA256: String
        }

        let fm = FileManager.default
        // The executable query and all sibling-product checks must address the
        // same canonical product. In particular, never query through an alias
        // while hashing a metallib/manifest beside its resolved destination.
        let binaryURL = URL(fileURLWithPath: path)
            .standardizedFileURL.resolvingSymlinksInPath()
        func queriedBuildContract() -> BuildContract? {
            let process = Process()
            let finished = DispatchSemaphore(value: 0)
            let stdoutURL = fm.temporaryDirectory.appendingPathComponent(
                "blackhole-build-contract-\(UUID().uuidString).json",
                isDirectory: false
            )
            guard fm.createFile(atPath: stdoutURL.path, contents: nil),
                  let stdoutHandle = try? FileHandle(forWritingTo: stdoutURL) else {
                return nil
            }
            defer {
                try? stdoutHandle.close()
                try? fm.removeItem(at: stdoutURL)
            }
            process.executableURL = binaryURL
            process.arguments = ["--print-build-contract"]
            // A regular file makes reading bounded even if a background
            // grandchild inherits stdout after the queried process exits.
            process.standardOutput = stdoutHandle
            process.standardError = FileHandle.nullDevice
            process.terminationHandler = { _ in finished.signal() }
            do {
                try process.run()
            } catch {
                return nil
            }

            // This runs on the GUI launch/cache path. Never let a corrupt or
            // unrelated executable stall the UI while claiming to be a renderer.
            // A first launch can include macOS executable-policy inspection.
            // Keep this bounded, but leave enough headroom that a valid cold
            // product is not intermittently classified as stale.
            if finished.wait(timeout: .now() + 1.25) == .timedOut {
                if process.isRunning { process.terminate() }
                if finished.wait(timeout: .now() + 0.25) == .timedOut,
                   process.isRunning {
                    _ = Darwin.kill(process.processIdentifier, SIGKILL)
                    _ = finished.wait(timeout: .now() + 0.25)
                }
                return nil
            }
            guard process.terminationStatus == 0 else { return nil }
            try? stdoutHandle.synchronize()
            guard let reader = try? FileHandle(forReadingFrom: stdoutURL) else { return nil }
            defer { try? reader.close() }
            let data = (try? reader.read(upToCount: 16 * 1024 + 1)) ?? nil
            guard let data else { return nil }
            guard !data.isEmpty, data.count <= 16 * 1024 else { return nil }
            return try? JSONDecoder().decode(BuildContract.self, from: data)
        }

        guard let binaryValues = try? binaryURL.resourceValues(
            forKeys: [.isRegularFileKey, .fileSizeKey, .contentModificationDateKey]
        ),
        binaryValues.isRegularFile == true,
        (binaryValues.fileSize ?? 0) > 0,
        fm.isExecutableFile(atPath: binaryURL.path),
        let binaryDate = binaryValues.contentModificationDate else {
            return false
        }
        let metallibURL = binaryURL.deletingLastPathComponent()
            .appendingPathComponent("default.metallib", isDirectory: false)
            .standardizedFileURL.resolvingSymlinksInPath()
        let manifestURL = binaryURL.deletingLastPathComponent()
            .appendingPathComponent("renderer_product_pair_v1.json", isDirectory: false)
            .standardizedFileURL.resolvingSymlinksInPath()
        guard let metallibValues = try? metallibURL.resourceValues(
            forKeys: [.isRegularFileKey, .fileSizeKey, .contentModificationDateKey]
        ),
        metallibValues.isRegularFile == true,
        (metallibValues.fileSize ?? 0) > 0,
        let metallibDate = metallibValues.contentModificationDate else {
            return false
        }
        guard let metallibData = try? Data(contentsOf: metallibURL, options: .mappedIfSafe),
              !metallibData.isEmpty else {
            return false
        }
        let metallibSHA256 = SHA256.hash(data: metallibData)
            .map { String(format: "%02x", $0) }.joined()
        guard let binaryData = try? Data(contentsOf: binaryURL, options: .mappedIfSafe),
              !binaryData.isEmpty,
              let manifestValues = try? manifestURL.resourceValues(
                  forKeys: [.isRegularFileKey, .fileSizeKey]
              ),
              manifestValues.isRegularFile == true,
              let manifestSize = manifestValues.fileSize,
              manifestSize > 0,
              manifestSize <= 16 * 1024,
              let manifestData = try? Data(contentsOf: manifestURL, options: .mappedIfSafe),
              let manifest = try? JSONDecoder().decode(ProductPairManifest.self, from: manifestData) else {
            return false
        }
        let binarySHA256 = SHA256.hash(data: binaryData)
            .map { String(format: "%02x", $0) }.joined()
        let manifestSHA256 = SHA256.hash(data: manifestData)
            .map { String(format: "%02x", $0) }.joined()
        let root = ProjectPaths.repositoryRoot.standardizedFileURL.resolvingSymlinksInPath()
        func currentSourceAggregate() -> (count: Int, sha256: String)? {
            let projectFile = root.appendingPathComponent("Blackhole.xcodeproj/project.pbxproj")
            let pairScript = root.appendingPathComponent("scripts/write_renderer_product_pair_manifest.sh")
            let inputFileList = root.appendingPathComponent("scripts/renderer_product_pair_inputs.xcfilelist")
            let sourceRoot = root.appendingPathComponent("Blackhole", isDirectory: true)
            guard let fileListText = try? String(contentsOf: inputFileList, encoding: .utf8) else {
                return nil
            }
            var entries = fileListText.components(separatedBy: .newlines)
            if entries.last == "" { entries.removeLast() }
            guard !entries.isEmpty,
                  entries.allSatisfy({ !$0.isEmpty }),
                  entries == entries.sorted(),
                  Set(entries).count == entries.count else {
                return nil
            }
            let prefix = "$(SRCROOT)/"
            let relativePaths = entries.compactMap { entry -> String? in
                guard entry.hasPrefix(prefix) else { return nil }
                let relative = String(entry.dropFirst(prefix.count))
                guard !relative.isEmpty,
                      relative != "..",
                      !relative.hasPrefix("../"),
                      !relative.contains("/../"),
                      !relative.hasSuffix("/..") else { return nil }
                if relative == "Blackhole.xcodeproj/project.pbxproj"
                    || relative == "scripts/renderer_product_pair_inputs.xcfilelist"
                    || relative == "scripts/write_renderer_product_pair_manifest.sh" {
                    return relative
                }
                guard relative.hasPrefix("Blackhole/"),
                      ["swift", "metal", "metalh"].contains(
                          URL(fileURLWithPath: relative).pathExtension.lowercased()
                      ) else { return nil }
                return relative
            }
            guard relativePaths.count == entries.count else { return nil }

            var actualPaths = [projectFile, inputFileList, pairScript]
            guard let enumerator = fm.enumerator(
                at: sourceRoot,
                includingPropertiesForKeys: [.isRegularFileKey, .isSymbolicLinkKey],
                options: [.skipsHiddenFiles]
            ) else { return nil }
            for case let url as URL in enumerator {
                guard ["swift", "metal", "metalh"].contains(url.pathExtension.lowercased()),
                      let values = try? url.resourceValues(
                          forKeys: [.isRegularFileKey, .isSymbolicLinkKey]
                      ),
                      values.isRegularFile == true else { continue }
                actualPaths.append(url)
            }
            let rootPrefix = root.path.hasSuffix("/") ? root.path : root.path + "/"
            let actualRelativePaths = actualPaths.compactMap { url -> String? in
                let standardized = url.standardizedFileURL
                guard standardized.path.hasPrefix(rootPrefix) else { return nil }
                return String(standardized.path.dropFirst(rootPrefix.count))
            }.sorted()
            guard actualRelativePaths.count == actualPaths.count,
                  actualRelativePaths == relativePaths else { return nil }

            var aggregate = SHA256()
            for relative in relativePaths {
                let url = root.appendingPathComponent(relative, isDirectory: false)
                let resolved = url.standardizedFileURL.resolvingSymlinksInPath()
                guard resolved.path.hasPrefix(rootPrefix),
                      let values = try? url.resourceValues(
                    forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey]
                ),
                values.isRegularFile == true,
                values.isSymbolicLink != true,
                let size = values.fileSize,
                let data = try? Data(contentsOf: url, options: .mappedIfSafe) else {
                    return nil
                }
                let digest = SHA256.hash(data: data)
                    .map { String(format: "%02x", $0) }.joined()
                var record = Data(relative.utf8)
                record.append(0)
                record.append(contentsOf: digest.utf8)
                record.append(0)
                record.append(contentsOf: String(size).utf8)
                record.append(10)
                aggregate.update(data: record)
            }
            return (
                relativePaths.count,
                aggregate.finalize().map { String(format: "%02x", $0) }.joined()
            )
        }
        guard let sourceAggregate = currentSourceAggregate() else { return false }
        guard manifest.schema == "blackhole-renderer-product-pair-v1",
              manifest.executableFileName == binaryURL.lastPathComponent,
              manifest.executableSHA256 == binarySHA256,
              manifest.metalLibraryFileName == "default.metallib",
              manifest.metalLibrarySHA256 == metallibSHA256,
              manifest.metalLibraryLoadPolicy == "executable-adjacent-v1",
              manifest.productPairPolicy == "adjacent-sha256-manifest-v1",
              manifest.metalMathMode == requiredMathMode,
              manifest.atlasStackProtocol == "schema-v3-linear-clamped-axisymmetric-local-moments-v1",
              manifest.serveTimeProtocol == "time-phase-seq-fast-v1",
              manifest.sourceSelection == "renderer-product-pair-xcfilelist-v1",
              manifest.sourceFileCount == sourceAggregate.count,
              manifest.sourceAggregateSHA256 == sourceAggregate.sha256 else {
            return false
        }
        // Optimizers may remove or merge literal strings, so scanning Mach-O
        // bytes is not a build-protocol contract. Independently validate the
        // build manifest and both artifact hashes, then require the executable's
        // host-only ABI query to report that same exact product.
        guard let contract = queriedBuildContract(),
              contract.schema == "blackhole-renderer-build-contract-v3",
              contract.packedABIValidated,
              contract.productPairManifestSchema == manifest.schema,
              contract.productPairManifestFileName == manifestURL.lastPathComponent,
              contract.productPairManifestSHA256 == manifestSHA256,
              contract.executableFileName == manifest.executableFileName,
              contract.executableSHA256 == binarySHA256,
              contract.productPairPolicy == manifest.productPairPolicy,
              contract.metalLibraryFileName == manifest.metalLibraryFileName,
              contract.metalLibrarySHA256 == metallibSHA256,
              contract.metalLibraryLoadPolicy == manifest.metalLibraryLoadPolicy,
              contract.metalMathMode == manifest.metalMathMode,
              contract.atlasStackProtocol == manifest.atlasStackProtocol,
              contract.serveTimeProtocol == manifest.serveTimeProtocol,
              contract.sourceSelection == manifest.sourceSelection,
              contract.sourceFileCount == manifest.sourceFileCount,
              contract.sourceAggregateSHA256 == manifest.sourceAggregateSHA256 else {
            return false
        }
        let projectFile = root.appendingPathComponent("Blackhole.xcodeproj/project.pbxproj")
        guard let projectDate = (try? fm.attributesOfItem(
            atPath: projectFile.path
        )[.modificationDate]) as? Date else {
            return false
        }
        if projectDate > min(binaryDate, metallibDate) { return false }

        func sourceTreeIsCurrent(
            _ sourceRoot: URL,
            extensions: Set<String>,
            artifactDate: Date
        ) -> Bool {
            guard let enumerator = fm.enumerator(
                at: sourceRoot,
                includingPropertiesForKeys: [.contentModificationDateKey, .isRegularFileKey],
                options: [.skipsHiddenFiles]
            ) else { return false }
            for case let url as URL in enumerator {
                guard extensions.contains(url.pathExtension.lowercased()) else { continue }
                guard let values = try? url.resourceValues(
                    forKeys: [.contentModificationDateKey, .isRegularFileKey]
                ),
                values.isRegularFile == true,
                let modified = values.contentModificationDate else {
                    return false
                }
                if modified > artifactDate { return false }
            }
            return true
        }

        // Swift and Metal are separate build artifacts. A Metal-only rebuild may
        // legitimately leave the host executable's mtime unchanged, so compare
        // each source family with the artifact that actually consumes it. Scan
        // all of Blackhole for Metal inputs to include top-level translation
        // units such as integral.metal and compose_only.metal.
        return sourceTreeIsCurrent(
            root.appendingPathComponent("Blackhole"),
            extensions: ["swift"],
            artifactDate: binaryDate
        ) && sourceTreeIsCurrent(
            root.appendingPathComponent("Blackhole"),
            extensions: ["metal", "metalh"],
            artifactDate: metallibDate
        )
    }

    // MARK: - Interactive preview (persistent warm renderer)

    func setPreviewRadius(_ value: Double) { camera.setRadius(value); cameraEdited() }
    func setPreviewAzimuth(_ value: Double) { camera.setAzimuthDegrees(value); cameraEdited() }
    func setPreviewElevation(_ value: Double) { camera.setElevationDegrees(value); cameraEdited() }
    func setPreviewFov(_ value: Double) { camera.setFov(value); cameraEdited() }
    func resetPreviewCamera() {
        if sceneModeEnabled && composerExactCamera != nil { applyComposerCamera() } else { camera.reset() }
        cameraEdited()
    }

    private func cameraEdited() {
        objectWillChange.send()
        refinePreview()
    }

    func setPreviewInteracting(_ value: Bool) {
        if isPreviewInteracting != value { isPreviewInteracting = value }
    }

    func previewCameraDidCommit() { objectWillChange.send() }

    /// Stream the current pose to the warm renderer at the fast (low) resolution
    /// and the fast trace profile — called continuously while the camera is being
    /// dragged (renders coalesce). A live camera move abandons any refine climb.
    func streamPreviewCamera() {
        ladderActive = false
        sendPreview(width: previewQuality.fastWidth, fast: true)
    }

    /// Render the current pose progressively — used when the camera settles, on a
    /// settings change, or as the manual trigger. Starts the resolution ladder at
    /// its first (intermediate) step; `advanceLadder` climbs to full width as each
    /// frame arrives.
    func requestPreviewRender() { refinePreview() }
    func renderPreviewNow() { refinePreview() }

    /// Apply a camera/eye interpreter change (exposure, look, optics, eye) to the
    /// current preview WITHOUT a relaunch: resolve the new argv off the main actor
    /// (~0.1 s), then hand it to the warm process for a recompose. Falls back to a
    /// full render when the warm process isn't up yet (e.g. first frame).
    func requestPreviewReconfig() {
        guard autoPreview, !isRunning else { return }
        // Scene previews relaunch on any change (the setup token covers them).
        if sceneModeEnabled { return }
        let setupToken = previewSetupToken
        guard previewServer.canReconfigure(setupToken: setupToken) else {
            requestPreviewRender()
            return
        }
        previewReconfigGeneration += 1
        let generation = previewReconfigGeneration
        let cmdFile = makePreviewReconfigCmdFile()
        guard let invocation = previewPipelineInvocation(cmdFile: cmdFile) else {
            previewStatus = lastPreviewAdmissionError
                ?? "Preview admission rejected: current source or evidence binding is stale."
            return
        }
        DispatchQueue.global(qos: .userInitiated).async {
            let result = LauncherModel.fetchServeCommand(invocation: invocation, cmdFile: cmdFile)
            guard let argv = result.command,
                  argv.count >= 2 else {
                try? FileManager.default.removeItem(atPath: cmdFile)
                DispatchQueue.main.async { [weak self] in
                    guard let self, generation == self.previewReconfigGeneration else { return }
                    let detail = result.diagnostic.isEmpty ? "no command was produced" : result.diagnostic
                    let message = "Renderer/source preparation failed: \(detail)"
                    self.previewStatus = message
                    self.appendLog(message)
                }
                return
            }
            DispatchQueue.main.async { [weak self] in
                guard let self,
                      !self.isRunning,
                      generation == self.previewReconfigGeneration,
                      setupToken == self.previewSetupToken,
                      self.previewServer.reconfig(argvFile: cmdFile, setupToken: setupToken) else {
                    try? FileManager.default.removeItem(atPath: cmdFile)
                    return
                }
            }
        }
    }

    private func makePreviewReconfigCmdFile() -> String {
        previewReconfigCmdPrefix + UUID().uuidString + ".txt"
    }

    private func makePreviewServeCmdFile() -> String {
        previewServeCmdPrefix + UUID().uuidString + ".txt"
    }

    /// Catalog stars need a pixel well below a catalog cell (1.4 deg): under
    /// about 960 px across the frame the renderer switches demagnified sky to
    /// the cell-mean surface brightness, and bright stars show as cell-sized
    /// patches. With a catalog sky the settled preview frame is at least this
    /// wide; drag frames stay small.
    static let catalogPreviewMinWidth = 960

    private var activeRefineLadder: [Int] {
        let ladder = previewQuality.refineLadder
        guard sceneModeEnabled, composer.sky.usesCatalog,
              (ladder.last ?? 0) < Self.catalogPreviewMinWidth else { return ladder }
        return Array(ladder.dropLast()) + [Self.catalogPreviewMinWidth]
    }

    func refinePreview() {
        refineLadderWidths = activeRefineLadder
        guard let first = refineLadderWidths.first else {
            ladderActive = false
            sendPreview(width: previewQuality.refineWidth, fast: false)
            return
        }
        ladderStep = 0
        ladderActive = true
        ladderPendingWidth = previewSize(width: first).width
        // Intermediate rungs use the fast trace profile (they exist to show
        // something sharper quickly); only the ladder-top frame renders with the
        // exact final-render integrator.
        sendPreview(width: first, fast: refineLadderWidths.count > 1)
    }

    /// Called for every frame the warm renderer delivers. When a refine climb is
    /// active and the arriving frame matches the width we last requested, dispatch
    /// the next-higher rung; the initial launch frame and any stale drag frames
    /// have a different width and are ignored.
    private func advanceLadder(renderedWidth: Int) {
        guard ladderActive, renderedWidth == ladderPendingWidth else { return }
        ladderStep += 1
        guard ladderStep < refineLadderWidths.count else {
            ladderActive = false
            return
        }
        let next = refineLadderWidths[ladderStep]
        ladderPendingWidth = previewSize(width: next).width
        sendPreview(width: next, fast: ladderStep < refineLadderWidths.count - 1)
    }

    /// Pixel width of a decoded preview frame (used to identify its ladder rung).
    private static func pixelWidth(of image: NSImage) -> Int {
        if let rep = image.representations.first as? NSBitmapImageRep { return rep.pixelsWide }
        return Int(image.size.width.rounded())
    }

    /// (Re)configure the warm serve process for the current setup and send the
    /// current camera pose at the given resolution. `fast` selects the drag-grade
    /// trace profile (bigger integrator steps, ~3x quicker frames).
    private func sendPreview(width baseWidth: Int, fast: Bool = false) {
        guard autoPreview, !isRunning else { return }
        if sceneModeEnabled {
            sendScenePreview(width: baseWidth, fast: fast)
            return
        }
        guard sourceDataReady else {
            previewStatus = sourceDataStatus
            isPreviewRendering = false
            return
        }
        let size = previewSize(width: baseWidth)
        previewPixelSize = "\(size.width)x\(size.height)"
        let setupToken = previewSetupToken
        if setupToken != previewActiveSetupToken {
            previewActiveSetupToken = setupToken
            previewReconfigGeneration += 1
        }
        let cmdFile = makePreviewServeCmdFile()
        guard let invocation = previewPipelineInvocation(cmdFile: cmdFile) else {
            previewStatus = lastPreviewAdmissionError
                ?? "Preview admission rejected: current source or evidence binding is stale."
            isPreviewRendering = false
            return
        }
        previewServer.configure(token: setupToken, imageOut: previewOutputPath) {
            let result = LauncherModel.fetchServeCommand(invocation: invocation, cmdFile: cmdFile)
            try? FileManager.default.removeItem(atPath: cmdFile)
            return result
        }
        let eye = camera.state.eye
        let roll = Double(camera.state.roll) * 180.0 / .pi
        let line = "\(Double(eye.x)) \(Double(eye.y)) \(Double(eye.z)) \(Double(camera.state.fov)) \(roll) \(size.width) \(size.height)"
        previewServer.render(camera: line, fast: fast)
    }

    private func sendScenePreview(width baseWidth: Int, fast: Bool) {
        let size = previewSize(width: baseWidth)
        previewPixelSize = "\(size.width)x\(size.height)"
        let setupToken = previewSetupToken
        if setupToken != previewActiveSetupToken {
            previewActiveSetupToken = setupToken
            previewReconfigGeneration += 1
        }
        let command = scenePreviewCommand()
        guard command.command != nil else {
            previewStatus = command.diagnostic
            isPreviewRendering = false
            return
        }
        previewServer.configure(token: setupToken, imageOut: previewOutputPath) { command }
        let eye = camera.state.eye
        let roll = Double(camera.state.roll) * 180.0 / .pi
        let line = "\(Double(eye.x)) \(Double(eye.y)) \(Double(eye.z)) \(Double(camera.state.fov)) \(roll) \(size.width) \(size.height)"
        previewServer.render(camera: line, fast: fast)
    }

    /// Geometry/source setup. When THIS changes the warm serve must relaunch (new
    /// disk atlas / trace). Camera-interpreter options are deliberately excluded —
    /// they flow through `reconfig` (no relaunch), see `previewInterpreterToken`.
    /// The fixed-contract MRI PreviewRelease compose is the exception: changing
    /// an interpreter field can require a different Metal entry point, so include
    /// the interpreter token and relaunch instead of silently reusing a pipeline
    /// specialized for the old eye contract.
    var previewSetupToken: String {
        if sceneModeEnabled {
            // Camera flags are excluded: the serve protocol sends the pose per frame.
            let flags = composerSceneFlags(for: composerPreviewState).flags ?? ["unavailable"]
            let cameraFlags: Set<String> = ["--camX", "--camY", "--camZ", "--fov", "--roll"]
            return (["composer"] + Composer.groups(flags).filter { !cameraFlags.contains($0.flag) }
                .flatMap { [$0.flag] + $0.values }).joined(separator: "|")
        }
        var fields = [
            selectedSourceID, String(describing: blackHoleMetric), String(spin),
            String(describing: observerMode), renderIntentID,
            scienceCertificationID,
            diskHDF5Path, "\(outputSize.width)x\(outputSize.height)"
        ]
        if selectedSourceID == "mri-shearing-box-disk-v1" {
            fields.append(mriValidatedSourceBinding?.path ?? "unvalidated-path")
            fields.append(mriValidatedSourceBinding?.sourceSHA256 ?? "unvalidated-sha")
            fields.append(mriValidatedSourceBinding?.runIdentitySHA256 ?? "trusted-bootstrap")
            if let artifact = mriArtifactAdmission {
                fields.append(artifact.token)
                fields.append(artifact.atlas.path)
                fields.append(artifact.atlas.sha256)
                fields.append(String(describing: artifact.atlas.stamp))
                fields.append(artifact.manifest?.path ?? "single-atlas")
                fields.append(artifact.manifest?.sha256 ?? "no-manifest")
                fields.append(
                    artifact.manifest.map {
                        String(describing: $0.stamp)
                    } ?? "no-manifest-stamp"
                )
                fields.append(artifact.atlasBuilder.path)
                fields.append(artifact.atlasBuilder.sha256)
                fields.append(artifact.stackBuilder.path)
                fields.append(artifact.stackBuilder.sha256)
                fields.append(artifact.identityValidator.path)
                fields.append(artifact.identityValidator.sha256)
            } else {
                fields.append("unvalidated-artifact-fingerprint")
            }
            fields.append(previewInterpreterToken)
        }
        return fields.joined(separator: "|")
    }

    /// Camera/eye interpreter options (exposure, look, optics, eye). Changing any of
    /// these re-renders the current view via `reconfig` — the warm runtime is reused
    /// and only the compose stage changes, so it adjusts like a Lightroom edit.
    var previewInterpreterToken: String {
        [
            String(describing: exposureProgram), String(exposureEV),
            String(fNumber), String(iso), shutter,
            String(enableColorGrade), String(allowExperimentalCinematicControls),
            String(enableCinematicEffects), String(enableDepthOfField),
            String(flareStrength), String(diffractionStrength), String(focusDepth),
            String(motionBlurSamples), String(motionBlurTimeLapse),
            String(describing: cameraPhotonNoise), String(cameraPhotonScale),
            String(psfSigma), String(readNoise), String(shotNoise),
            String(describing: eyePhotometric), String(useEyeND), String(eyeND),
            String(useEyeAdaptation), String(eyeAdaptation)
        ].joined(separator: "|")
    }

    /// The run_pipeline.sh + BH_PRINT_CMD invocation that yields the translated
    /// binary argv for the current setup (built on the main actor; run off it).
    private func previewPipelineInvocation(cmdFile: String) -> PreviewPipelineInvocation? {
        let gateInputs = commandInputs(noBuild: true)
        if let reason = RenderCommandPlanner.preflightAdmissionError(
            for: gateInputs,
            interactivePreview: true
        ) {
            lastPreviewAdmissionError = "[Render admission rejected: \(reason)]"
            return nil
        }
        let previewFastMath = selectedSourceID == "mri-shearing-box-disk-v1"
        let binaryCurrent = previewFastMath
            ? Self.previewFastBlackholeBinaryIsCurrent
            : Self.blackholeBinaryIsCurrent
        let inputs = commandInputs(noBuild: binaryCurrent)
        let launch = previewSize(width: previewQuality.fastWidth)
        let plan = RenderCommandPlanner.previewPlan(for: inputs, width: launch.width, height: launch.height, output: previewOutputPath)
        guard plan.admissionError == nil else {
            lastPreviewAdmissionError = plan.commandPreview
            return nil
        }
        lastPreviewAdmissionError = nil
        // Bake a preview-specific collisions path into the emitted binary command
        // so the warm serve never clashes with a final render's collisions file.
        var env = processEnvironment(
            root: plan.repositoryRoot.path,
            collisionsOut: "/private/tmp/gargantua_gui_serve_collisions.bin",
            etaHistory: nil,
            previewFastMath: previewFastMath
        )
        env["BH_PRINT_CMD"] = cmdFile
        return PreviewPipelineInvocation(
            executable: "/bin/bash",
            arguments: [plan.executablePath] + plan.arguments,
            currentDirectory: plan.repositoryRoot.path,
            environment: env
        )
    }

    /// Runs run_pipeline.sh in BH_PRINT_CMD mode (off the main actor) and returns
    /// the translated binary argv, building the renderer first if it is missing.
    nonisolated static func fetchServeCommand(invocation: PreviewPipelineInvocation, cmdFile: String) -> PreviewCommandResult {
        try? FileManager.default.removeItem(atPath: cmdFile)
        do {
            func run(arguments: [String]) throws -> ProcessLogCapture.Result {
                let process = Process()
                process.executableURL = URL(fileURLWithPath: invocation.executable)
                process.arguments = arguments
                process.currentDirectoryURL = URL(fileURLWithPath: invocation.currentDirectory)
                process.environment = invocation.environment
                return try ProcessLogCapture.run(process)
            }

            var result = try run(arguments: invocation.arguments)
            var output = String(data: result.output, encoding: .utf8) ?? ""

            // `binaryIsCurrent` and run_pipeline's product-pair check are two
            // independent snapshots. A source edit or a partially replaced
            // cache can make the pair stale between them. Preview is allowed to
            // rebuild, so recover this narrow TOCTOU case once instead of
            // surfacing an avoidable "render error". Other preparation errors
            // remain fail-closed and are never hidden by a broad retry.
            let staleProductPair =
                output.contains("current cached renderer product triplet not found") ||
                output.contains("renderer product triplet is missing, stale, or content-mismatched")
            if result.terminationStatus != 0,
               staleProductPair,
               invocation.arguments.contains("--no-build") {
                try? FileManager.default.removeItem(atPath: cmdFile)
                let rebuildingArguments = invocation.arguments.filter { $0 != "--no-build" }
                result = try run(arguments: rebuildingArguments)
                output = String(data: result.output, encoding: .utf8) ?? ""
            }
            let diagnosticLines = output
                .split(whereSeparator: \.isNewline)
                .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }
                .filter { !$0.isEmpty }
            let diagnostic = String(
                diagnosticLines.suffix(12).joined(separator: "\n").suffix(6_000)
            )
            guard result.terminationStatus == 0 else {
                return PreviewCommandResult(
                    command: nil,
                    diagnostic: diagnostic.isEmpty
                        ? "preparation exited with status \(result.terminationStatus)"
                        : diagnostic
                )
            }
            guard let text = try? String(contentsOfFile: cmdFile, encoding: .utf8) else {
                return PreviewCommandResult(command: nil, diagnostic: diagnostic)
            }
            let lines = text.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
            return PreviewCommandResult(
                command: lines.count >= 2 ? lines : nil,
                diagnostic: diagnostic
            )
        } catch {
            return PreviewCommandResult(command: nil, diagnostic: error.localizedDescription)
        }
    }

    private func previewSize(width baseWidth: Int) -> (width: Int, height: Int) {
        // Render at the VIEWPORT's aspect so the preview fills the window; the
        // final-output aspect is shown as a white overlay, not by cropping.
        let aspect = (previewViewportAspect.isFinite && previewViewportAspect > 0.05) ? previewViewportAspect : (16.0 / 9.0)
        let w = max(16, baseWidth)
        let h = max(16, Int((Double(w) / aspect).rounded()))
        return (w - (w % 2), h - (h % 2))
    }

    /// The preview viewport reports its on-screen aspect (w/h) here. When it changes
    /// meaningfully, re-render so the preview keeps filling the resized window. This
    /// only changes frame dimensions (handled per-frame by the warm serve), so it
    /// does NOT relaunch the renderer.
    func updatePreviewViewportAspect(_ aspect: Double) {
        guard aspect.isFinite, aspect > 0.05, aspect < 20 else { return }
        guard abs(aspect - previewViewportAspect) > 0.02 else { return }
        previewViewportAspect = aspect
        refinePreview()
    }

    // MARK: - Final render

    func runRender() {
        guard !isRunning, !mriCommandAdmissionInFlight else { return }
        if sceneModeEnabled {
            beginSceneRender()
            return
        }
        if let reason = RenderCommandPlanner.preflightAdmissionError(
            for: commandInputs(noBuild: true),
            interactivePreview: false
        ) {
            let message = "[Render admission rejected: \(reason)]"
            resultStatus = message
            logText = message
            return
        }
        guard sourceDataReady else {
            resultStatus = sourceDataStatus
            logText = sourceDataStatus
            if selectedSourceID == "mri-shearing-box-disk-v1" {
                invalidateMRIPlaybackCache()
                resetMRISemanticPreflightForCurrentSelection()
                scheduleExternalMRIStackPreparationIfNeeded()
            }
            return
        }
        if selectedSourceID == "mri-shearing-box-disk-v1" {
            guard let binding = mriValidatedSourceBinding,
                  let artifactAdmission = mriArtifactAdmission else {
                resultStatus = "MRI render admission rejected: no validated source/artifact binding."
                return
            }
            let generation = mriPreflightGeneration
            let selectedPath = binding.path
            mriCommandAdmissionInFlight = true
            resultStatus = "Re-hashing the selected MRI source and admitted artifacts before final render…"
            DispatchQueue.global(qos: .userInitiated).async {
                let verified = ProjectPaths.verifiedMRISourceBinding(
                    path: selectedPath,
                    expectedSHA256: binding.sourceSHA256,
                    runIdentitySHA256: binding.runIdentitySHA256
                )
                let artifactsCurrent =
                    ProjectPaths.mriArtifactAdmissionIsCurrent(
                        artifactAdmission,
                        verifySHA256: true
                    )
                DispatchQueue.main.async { [weak self] in
                    guard let self else { return }
                    self.mriCommandAdmissionInFlight = false
                    guard generation == self.mriPreflightGeneration,
                          self.selectedSourceID == "mri-shearing-box-disk-v1" else {
                        return
                    }
                    guard self.mriValidatedSourceBinding == binding,
                          self.mriArtifactAdmission == artifactAdmission,
                          artifactsCurrent,
                          let verified,
                          verified == binding else {
                        self.rejectStaleMRIArtifactAdmission(
                            reason: "MRI source, atlas, manifest, dependent artifact, or active builder changed after preflight"
                        )
                        self.resultStatus = "MRI render admission rejected: source/artifact evidence changed after preflight; automatic re-preparation was requested."
                        self.logText = self.resultStatus
                        return
                    }
                    self.mriCommandCurrentSourceSHA256 = verified.sourceSHA256
                    self.beginFinalRender()
                }
            }
            return
        }
        beginFinalRender()
    }

    private func beginFinalRender() {
        guard !isRunning else { return }
        ladderActive = false
        stopMRIAnimation(settle: false)
        previewReconfigGeneration += 1
        previewServer.shutdown() // free the GPU for the full-resolution render
        // Evaluate the content/source freshness gate once at click time. Keeping
        // it out of commandPreview avoids repeatedly hashing the product/source
        // tree during normal SwiftUI body evaluation.
        let finalNoBuild = Self.effectiveFinalNoBuild(
            requested: noBuild,
            rendererCurrent: Self.blackholeBinaryIsCurrent
        )
        let plan = RenderCommandPlanner.plan(for: commandInputs(noBuild: finalNoBuild))
        guard plan.admissionError == nil else {
            resultStatus = plan.commandPreview
            logText = plan.commandPreview
            return
        }
        runningRenderSourceID = selectedSourceID
        runningRenderInputProvenance = renderInputProvenance
        resultImage = nil
        resultFrameSourceID = nil
        resultFrameInputProvenance = nil
        resultStatus = "Final render in progress for \(selectedSourceID)…"
        isRunning = true
        progressFraction = 0.01
        progressLabel = "Preparing final render"
        progressWorkLabel = workLabel(for: plan)
        logText = "Running final render...\n\n\(plan.commandPreview)"
        startProcess(plan: plan)
    }

    /// Scene-file render: the renderer runs the scene directly (run_scene.sh),
    /// with the Scene panel's output format and overrides on the command line.
    private func beginSceneRender() {
        guard !isRunning else { return }
        let plan = scenePlan
        guard plan.admissionError == nil else {
            resultStatus = plan.commandPreview
            logText = plan.commandPreview
            return
        }
        ladderActive = false
        stopMRIAnimation(settle: false)
        previewReconfigGeneration += 1
        previewServer.shutdown() // free the GPU for the full-resolution render
        runningRenderSourceID = selectedSourceID
        runningRenderInputProvenance = renderInputProvenance
        resultImage = nil
        resultFrameSourceID = nil
        resultFrameInputProvenance = nil
        resultStatus = "Render in progress (\(composerMatter?.title ?? "composer"))…"
        isRunning = true
        progressFraction = 0.01
        progressLabel = "Preparing scene render"
        progressWorkLabel = plan.sweepFrames.map { "\($0) video frames" } ?? workLabel(for: plan)
        logText = "Running scene render...\n\n\(plan.commandPreview)"
        startProcess(plan: plan)
    }

    func revealSceneVideo() {
        guard let path = sceneVideoPath, FileManager.default.fileExists(atPath: path) else { return }
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)])
    }

    func stopRender() {
        guard isRunning else { return }
        appendLog("Stopping final render...")
        runningProcess?.terminate()
    }

    func copyCommandToPasteboard() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(commandPreview, forType: .string)
    }

    func chooseDiskHDF5() {
        let panel = NSOpenPanel()
        if selectedSourceID == "mri-shearing-box-disk-v1" {
            panel.allowedContentTypes = ["h5", "hdf5", "athdf"].compactMap {
                UTType(filenameExtension: $0)
            }
        }
        panel.allowsMultipleSelection = false
        panel.canChooseDirectories = false
        panel.canChooseFiles = true
        panel.prompt = "Choose"
        if panel.runModal() == .OK, let url = panel.url {
            diskHDF5Path = url.path
        }
    }

    func prepareMRIPreviewData() {
        guard selectedSourceID == "mri-shearing-box-disk-v1", !isPreparingMRIData else { return }
        let explicit = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
        if !explicit.isEmpty {
            let requested = (explicit.hasPrefix("/")
                ? URL(fileURLWithPath: explicit)
                : ProjectPaths.repositoryRoot.appendingPathComponent(explicit))
                .standardizedFileURL.resolvingSymlinksInPath().path
            if !ProjectPaths.isBundledMRISnapshot(requested) {
                guard ProjectPaths.isSupportedMRIHDF5Path(requested) else {
                    mriSemanticPreflightState = .invalid(
                        path: requested,
                        reason: "MRI source must be a .h5, .hdf5, or .athdf file."
                    )
                    previewStatus = sourceDataStatus
                    return
                }
                guard FileManager.default.isReadableFile(atPath: requested) else {
                    mriSemanticPreflightState = .invalid(
                        path: requested,
                        reason: "Selected MRI HDF5 does not exist or is not readable."
                    )
                    previewStatus = sourceDataStatus
                    return
                }
                prepareExternalMRIAtlasStack(selectedSource: requested)
                return
            }
        }
        if let selected = resolvedSourceDataPath,
           !ProjectPaths.isBundledMRISnapshot(selected),
           FileManager.default.isReadableFile(atPath: selected) {
            prepareExternalMRIAtlasStack(selectedSource: selected)
            return
        }
        let root = ProjectPaths.repositoryRoot
        let script = root.appendingPathComponent("Blackhole/scripts/prepare_mri_shearing_box_preview.py")
        let output = root.appendingPathComponent("data/mri/shearing_box_snapshot.h5")
        let generation = mriPreflightGeneration
        isPreparingMRIData = true
        previewStatus = "Automatically preparing MRI preview/bootstrap (network clone/build may start); no radiative Teff; axisymmetric diagnostic moments only; no global morphology; scientificPromotion=false…"
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = ["python3", script.path, "--output", output.path]
        process.currentDirectoryURL = root
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let result = try ProcessLogCapture.run(process)
                let text = String(data: result.output, encoding: .utf8) ?? ""
                let playback = result.terminationStatus == 0
                    ? ProjectPaths.preparedMRIAtlasStack(
                        sourceDataPath: output.path
                    )
                    : nil
                let binding = playback?.selectedSourceSHA256.flatMap {
                    ProjectPaths.verifiedMRISourceBinding(
                        path: output.path,
                        expectedSHA256: $0,
                        runIdentitySHA256: ""
                    )
                }
                DispatchQueue.main.async { [weak self] in
                    guard let self else { return }
                    self.isPreparingMRIData = false
                    if result.terminationStatus == 0,
                       FileManager.default.isReadableFile(atPath: output.path),
                       let playback,
                       let binding,
                       let artifactAdmission = playback.artifactAdmission {
                        // Preparation may legitimately finish after the user
                        // switches sources. Preserve the MRI-owned path for the
                        // next selection, but never overwrite the active source
                        // field/status or launch a preview for the wrong model.
                        self.sourceDataPaths["mri-shearing-box-disk-v1"] = output.path
                        guard generation == self.mriPreflightGeneration,
                              self.selectedSourceID == "mri-shearing-box-disk-v1" else { return }
                        self.diskHDF5Path = output.path
                        guard self.installMRIAdmission(
                            binding: binding,
                            playback: playback,
                            singleAtlas: nil,
                            artifactAdmission: artifactAdmission
                        ) else { return }
                        self.setMRITimePhase(self.mriTimePhase)
                        self.previewStatus = "MRI preview/bootstrap prepared: no radiative Teff; axisymmetric diagnostic moments only; analytic NT body unchanged; scientificPromotion=false. Building schema-v3 cache…"
                        self.logText = text
                        self.requestPreviewRender()
                    } else if self.selectedSourceID == "mri-shearing-box-disk-v1" {
                        self.previewStatus = "MRI data preparation or hash-bound bootstrap admission failed — see log."
                        self.logText = text
                    }
                }
            } catch {
                DispatchQueue.main.async { [weak self] in
                    guard let self else { return }
                    self.isPreparingMRIData = false
                    if self.selectedSourceID == "mri-shearing-box-disk-v1" {
                        let message = "MRI data preparation failed: \(error.localizedDescription)"
                        self.previewStatus = message
                        self.appendLog(message)
                    }
                }
            }
        }
    }

    private func scheduleAutomaticMRIPreparationIfNeeded() {
        let explicit = diskHDF5Path.trimmingCharacters(in: .whitespacesAndNewlines)
        if !explicit.isEmpty {
            let requested = (explicit.hasPrefix("/")
                ? URL(fileURLWithPath: explicit)
                : ProjectPaths.repositoryRoot.appendingPathComponent(explicit))
                .standardizedFileURL.resolvingSymlinksInPath().path
            // An explicit external path is authoritative. Its semantic
            // preflight owns readiness; never replace it with bootstrap data.
            if !ProjectPaths.isBundledMRISnapshot(requested) {
                return
            }
        }
        guard selectedSourceID == "mri-shearing-box-disk-v1",
              !sourceDataReady,
              !isPreparingMRIData else { return }
        previewStatus = "No schema-v3 hash-valid MRI source; automatic Athena++ preview/bootstrap preparation will start (network clone/build). No radiative Teff; axisymmetric diagnostics only; no global morphology; scientificPromotion=false."
        Task { @MainActor [weak self] in
            await Task.yield()
            guard let self,
                  self.selectedSourceID == "mri-shearing-box-disk-v1",
                  !self.sourceDataReady,
                  !self.isPreparingMRIData else { return }
            self.prepareMRIPreviewData()
        }
    }

    private func scheduleExternalMRIStackPreparationIfNeeded() {
        guard selectedSourceID == "mri-shearing-box-disk-v1",
              let selected = resolvedSourceDataPath,
              !ProjectPaths.isBundledMRISnapshot(selected),
              ProjectPaths.isSupportedMRIHDF5Path(selected),
              FileManager.default.isReadableFile(atPath: selected),
              !isPreparingMRIData else { return }
        guard !mriPreflightAllowsRender(path: selected) else { return }
        mriSemanticPreflightState = .preflighting(path: selected)
        previewStatus = "Semantically validating the selected MRI HDF5, then discovering compatible snapshots for a deterministic source-hash-bound stack…"
        Task { @MainActor [weak self] in
            await Task.yield()
            guard let self,
                  self.selectedSourceID == "mri-shearing-box-disk-v1",
                  self.resolvedSourceDataPath == selected,
                  !self.isPreparingMRIData else { return }
            self.prepareExternalMRIAtlasStack(selectedSource: selected)
        }
    }

    private func prepareExternalMRIAtlasStack(selectedSource: String) {
        guard !isPreparingMRIData else { return }
        let root = ProjectPaths.repositoryRoot
        let script = root.appendingPathComponent("Blackhole/scripts/prepare_external_mri_atlas_stack.py")
        let cacheRoot = ProjectPaths.physicsArtifactCacheRoot.path
        let selectedCanonical = URL(fileURLWithPath: selectedSource)
            .standardizedFileURL.resolvingSymlinksInPath().path
        let generation = mriPreflightGeneration
        isPreparingMRIData = true
        mriSemanticPreflightState = .preflighting(path: selectedCanonical)
        previewStatus = "Validating external MRI HDF5 semantics and preparing any compatible temporal cache; original files remain read-only…"
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = [
            "python3", script.path,
            "--selected", selectedCanonical,
            "--cache-root", cacheRoot,
        ]
        process.currentDirectoryURL = root
        DispatchQueue.global(qos: .userInitiated).async {
            do {
                let result = try ProcessLogCapture.run(process)
                let text = String(data: result.output, encoding: .utf8) ?? ""
                let report = Self.decodeMRIExternalPreparationReport(text)
                var binding: MRIValidatedSourceBinding?
                var playback: MRIAtlasPlaybackDescriptor?
                var singleAtlas: String?
                var singleAtlasAdmission: MRIValidatedAtlasAdmission?
                var admissionError: String?
                if result.terminationStatus == 0,
                   let report,
                   ["valid-stack", "valid-single"].contains(report.status),
                   let expectedSHA = report.selectedSourceSHA256,
                   let runIdentitySHA = report.runIdentitySHA256 {
                    binding = ProjectPaths.verifiedMRISourceBinding(
                        path: selectedCanonical,
                        expectedSHA256: expectedSHA,
                        runIdentitySHA256: runIdentitySHA
                    )
                    if let atlas = report.singleAtlas {
                        singleAtlasAdmission =
                            ProjectPaths.validatedExternalMRISingleAtlasAdmission(
                            atlas,
                            selectedSourcePath: selectedCanonical
                        )
                        singleAtlas = singleAtlasAdmission?.path
                    }
                    if report.status == "valid-stack" {
                        playback = ProjectPaths.preparedMRIAtlasStack(
                            sourceDataPath: selectedCanonical
                        )
                        let reportedManifest = report.manifest.map {
                            URL(fileURLWithPath: $0).standardizedFileURL
                                .resolvingSymlinksInPath().path
                        }
                        if playback?.selectedSourceSHA256 != expectedSHA
                            || playback?.runIdentitySHA256 != runIdentitySHA
                            || playback.map({
                                URL(fileURLWithPath: $0.manifest)
                                    .standardizedFileURL.resolvingSymlinksInPath().path
                            }) != reportedManifest {
                            playback = nil
                            admissionError = "prepared stack differs from the selected path/SHA/run identity report"
                        } else if playback?.artifactAdmission == nil {
                            playback = nil
                            admissionError = "prepared stack has no current atlas/manifest/builder fingerprint"
                        }
                    } else if singleAtlas == nil {
                        admissionError = "content-addressed single atlas failed independent validation"
                    }
                    if binding == nil {
                        admissionError = "selected source changed while GUI verified its exact SHA-256"
                    }
                }
                DispatchQueue.main.async { [weak self] in
                    guard let self else { return }
                    self.isPreparingMRIData = false
                    let currentCanonical = self.resolvedSourceDataPath.map {
                        URL(fileURLWithPath: $0).standardizedFileURL
                            .resolvingSymlinksInPath().path
                    }
                    let stillSelected =
                        generation == self.mriPreflightGeneration
                        && self.selectedSourceID == "mri-shearing-box-disk-v1"
                        && currentCanonical == selectedCanonical
                    if result.terminationStatus == 0, stillSelected,
                       report?.status == "valid-stack",
                       let binding,
                       let stack = playback,
                       let artifactAdmission = stack.artifactAdmission {
                        guard self.installMRIAdmission(
                            binding: binding,
                            playback: stack,
                            singleAtlas: singleAtlas,
                            artifactAdmission: artifactAdmission
                        ) else { return }
                        self.setMRITimePhase(self.mriTimePhase)
                        self.previewStatus = stack.rendersTemporalRadiance
                            ? "External MRI temporal stack ready: certified radiative photosphere + frame-wide T_eff moments; frame rendering enabled."
                            : "External MRI temporal stack ready: diagnostic-only playback; raw radiance static by contract."
                        self.logText = text
                        self.requestPreviewRender()
                    } else if result.terminationStatus == 0, stillSelected,
                              report?.status == "valid-single",
                              let binding,
                              let singleAtlas,
                              let singleAtlasAdmission {
                        let detail = report?.stackError?.trimmingCharacters(
                            in: .whitespacesAndNewlines
                        )
                        let stackDetail = (detail?.isEmpty == false)
                            ? (detail ?? "")
                            : "No compatible temporal stack is currently available."
                        guard self.installMRIAdmission(
                            binding: binding,
                            playback: nil,
                            singleAtlas: singleAtlas,
                            artifactAdmission:
                                singleAtlasAdmission.artifactAdmission,
                            singleDetail: stackDetail
                        ) else { return }
                        self.previewStatus = self.sourceDataStatus
                        self.logText = text
                        self.requestPreviewRender()
                    } else if stillSelected {
                        let reason = report?.error?.trimmingCharacters(
                            in: .whitespacesAndNewlines
                        )
                        let tail = text.split(separator: "\n", omittingEmptySubsequences: true)
                            .suffix(8).joined(separator: " · ")
                        let diagnostic = admissionError
                            ?? (reason?.isEmpty == false
                            ? (reason ?? "")
                            : (tail.isEmpty ? "no diagnostic output" : tail))
                        self.mriSemanticPreflightState = .invalid(
                            path: selectedCanonical,
                            reason: diagnostic
                        )
                        self.previewStatus = self.sourceDataStatus
                        self.logText = text
                    } else {
                        self.scheduleExternalMRIStackPreparationIfNeeded()
                    }
                }
            } catch {
                DispatchQueue.main.async { [weak self] in
                    guard let self else { return }
                    self.isPreparingMRIData = false
                    let currentCanonical = self.resolvedSourceDataPath.map {
                        URL(fileURLWithPath: $0).standardizedFileURL
                            .resolvingSymlinksInPath().path
                    }
                    if generation == self.mriPreflightGeneration,
                       self.selectedSourceID == "mri-shearing-box-disk-v1",
                       currentCanonical == selectedCanonical {
                        self.mriSemanticPreflightState = .invalid(
                            path: selectedCanonical,
                            reason: "Semantic preflight process failed: \(error.localizedDescription)"
                        )
                        self.previewStatus = self.sourceDataStatus
                        self.logText = error.localizedDescription
                    }
                }
            }
        }
    }

    nonisolated private static func decodeMRIExternalPreparationReport(
        _ text: String
    ) -> MRIExternalPreparationReport? {
        let candidates: [Substring]
        if let range = text.range(of: "\n{", options: .backwards) {
            let jsonStart = text.index(after: range.lowerBound)
            candidates = [text[jsonStart...]]
        } else if let first = text.firstIndex(of: "{") {
            candidates = [text[first...]]
        } else {
            candidates = []
        }
        for candidate in candidates {
            if let data = String(candidate).data(using: .utf8),
               let report = try? JSONDecoder().decode(
                    MRIExternalPreparationReport.self,
                    from: data
               ) {
                return report
            }
        }
        return nil
    }

    func setMRITimePhase(_ value: Double, fast: Bool = false, fromPlayback: Bool = false) {
        mriTimePhase = min(max(value, 0.0), 1.0)
        if isMRIAnimating && !fromPlayback {
            mriAnimationStartUptime = ProcessInfo.processInfo.systemUptime
            mriAnimationStartPhase = mriTimePhase
        }
        let playback = preparedMRIPlayback()
        if let sample = playback?.sample(at: mriTimePhase) {
            mriOrbit = sample.orbit
            mriActivityLevel = sample.activity
        }
        // Bootstrap/schema-3 local moments contain no radiative T_eff. Their
        // raw beauty image is therefore static by contract: Play updates only
        // the measured diagnostic and must not enqueue identical GPU renders.
        if playback?.rendersTemporalRadiance == true {
            previewServer.renderAtlasTime(
                mriTimePhase,
                fast: fast,
                certifiedRadiativeTeff: true
            )
        }
    }

    func toggleMRIAnimation() {
        if isMRIAnimating {
            stopMRIAnimation(settle: true)
            return
        }
        guard sourceDataReady, !isPreparingMRIData else {
            previewStatus = sourceDataStatus
            return
        }
        guard let playback = preparedMRIPlayback() else {
            previewStatus = "The selected MRI source has no matching temporal atlas stack."
            return
        }
        if playback.rendersTemporalRadiance && (!autoPreview || isRunning) {
            previewStatus = "Enable Live Preview before starting radiative MRI playback."
            return
        }
        mriSettleTargetPhase = nil
        if mriTimePhase >= 1.0 - 1.0e-12 {
            if playback.rendersTemporalRadiance {
                // Establish the animation-size camera request before phase 0 is
                // queued. PreviewServer gives camera work priority, so a Play
                // restart cannot accidentally begin with a slow settled-size
                // time render.
                ladderActive = false
                sendPreview(width: previewQuality.fastWidth, fast: true)
            }
            setMRITimePhase(0.0)
        } else if playback.rendersTemporalRadiance {
            ladderActive = false
            sendPreview(width: previewQuality.fastWidth, fast: true)
        }
        isMRIAnimating = true
        previewStatus = playback.rendersTemporalRadiance
            ? "MRI Play: certified radiative T_eff at fast preview resolution; renderer requests are coalesced, and Pause restores a settled full-profile frame."
            : "MRI Play is working: diagnostic statistics change with time; image morphology and analytic NT T_eff stay fixed."
        mriAnimationTimer?.invalidate()
        mriAnimationStartUptime = ProcessInfo.processInfo.systemUptime
        mriAnimationStartPhase = mriTimePhase
        // Drive phase at 30 Hz and let PreviewServer coalesce requests to the
        // newest phase. Producer cadence is independent of renderer throughput;
        // a 12 Hz producer unnecessarily capped otherwise responsive playback.
        let timer = Timer(timeInterval: 1.0 / 30.0, repeats: true) { [weak self] _ in
            // Capture the optional model as an immutable value before crossing
            // into the concurrently executed task. Referencing the closure's
            // mutable weak `self` capture from inside the task is rejected in
            // Swift 6 and could otherwise break MRI playback on a toolchain
            // upgrade even though it only warns in Swift 5 mode today.
            let model = self
            Task { @MainActor [model] in
                guard let model, model.isMRIAnimating else { return }
                let elapsed = ProcessInfo.processInfo.systemUptime - model.mriAnimationStartUptime
                let phase = model.mriAnimationStartPhase + model.mriAnimationCyclesPerSecond * elapsed
                if phase >= 1.0 {
                    model.setMRITimePhase(1.0, fast: true, fromPlayback: true)
                    model.stopMRIAnimation(settle: true)
                } else {
                    model.setMRITimePhase(phase, fast: true, fromPlayback: true)
                }
            }
        }
        RunLoop.main.add(timer, forMode: .common)
        mriAnimationTimer = timer
    }

    private func stopMRIAnimation(settle: Bool) {
        let wasAnimating = isMRIAnimating
        isMRIAnimating = false
        mriAnimationTimer?.invalidate()
        mriAnimationTimer = nil
        if settle && wasAnimating && preparedMRIPlayback()?.rendersTemporalRadiance == true {
            // Replace the last drag-grade animation frame with a settled,
            // full-integrator frame at the exact paused phase. The matching
            // acknowledgement then restarts the ordinary resolution ladder.
            mriSettleTargetPhase = mriTimePhase
            setMRITimePhase(mriTimePhase)
        } else if settle && wasAnimating {
            previewStatus = "MRI diagnostic playback paused; image morphology and analytic NT T_eff remained fixed by contract."
        } else if !settle {
            mriSettleTargetPhase = nil
        }
    }

    func revealOutput() {
        NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: outputPath)])
    }

    func refreshResult(sourceID: String? = nil, inputProvenance: String? = nil) {
        let boundSourceID = sourceID ?? resultFrameSourceID
        let boundInputProvenance = inputProvenance ?? resultFrameInputProvenance
        guard boundSourceID == selectedSourceID,
              boundInputProvenance == renderInputProvenance else {
            resultImage = nil
            resultFrameSourceID = nil
            resultFrameInputProvenance = nil
            resultStatus = FileManager.default.fileExists(atPath: outputPath)
                ? "Final output exists, but its source/input provenance is unavailable or stale. Render the selected input to display it."
                : "No final render loaded."
            return
        }
        let url = URL(fileURLWithPath: outputPath)
        if let image = NSImage(contentsOf: url) {
            resultImage = image
            resultFrameSourceID = boundSourceID
            resultFrameInputProvenance = boundInputProvenance
            resultStatus = url.lastPathComponent
        } else {
            resultImage = nil
            resultFrameSourceID = nil
            resultFrameInputProvenance = nil
            resultStatus = FileManager.default.fileExists(atPath: outputPath)
                ? "Final output exists but could not be decoded."
                : "No final render loaded."
        }
    }

    func setFNumberStop(index: Double) {
        let idx = min(max(Int(index.rounded()), 0), CameraStopTables.fNumbers.count - 1)
        fNumber = CameraStopTables.fNumbers[idx]
    }

    func setISOStop(index: Double) {
        let idx = min(max(Int(index.rounded()), 0), CameraStopTables.isoValues.count - 1)
        iso = CameraStopTables.isoValues[idx]
    }

    func setShutterStop(index: Double) {
        let idx = min(max(Int(index.rounded()), 0), CameraStopTables.shutters.count - 1)
        shutter = CameraStopTables.shutters[idx]
    }

    private func commandInputs(noBuild noBuildValue: Bool) -> RenderCommandInputs {
        let eye = camera.state.eye
        let rollDegrees = Double(camera.state.roll) * 180.0 / .pi
        return RenderCommandInputs(
            source: selectedSource,
            blackHoleMetric: blackHoleMetric,
            spin: spin,
            observerMode: observerMode,
            renderIntentID: renderIntentID,
            quality: quality,
            aspect: aspect,
            customWidth: customWidth,
            customHeight: customHeight,
            outputWidth: outputSize.width,
            outputHeight: outputSize.height,
            ssaa: ssaa,
            noBuild: noBuildValue,
            rayBundleMode: showAdvancedPhysics ? rayBundleMode : .off,
            rayBundleJacobianStrength: rayBundleJacobianStrength,
            rayBundleFootprintClamp: rayBundleFootprintClamp,
            useCustomCamera: true, // the orbit camera always drives both preview and final
            camX: Double(eye.x),
            camY: Double(eye.y),
            camZ: Double(eye.z),
            fov: Double(camera.state.fov),
            roll: rollDegrees,
            exposureProgram: exposureProgram,
            exposureEV: exposureEV,
            enableColorGrade: enableColorGrade,
            allowExperimentalCinematicControls: allowExperimentalCinematicControls,
            enableCinematicEffects: enableCinematicEffects,
            enableDepthOfField: enableDepthOfField,
            flareStrength: flareStrength,
            diffractionStrength: diffractionStrength,
            fNumber: fNumber,
            iso: iso,
            shutter: shutter,
            focusDepth: focusDepth,
            motionBlurSamples: Int(motionBlurSamples.rounded()),
            motionBlurTimeLapse: motionBlurTimeLapse,
            cameraPhotonNoise: cameraPhotonNoise,
            cameraPhotonScale: cameraPhotonScale,
            psfSigma: psfSigma,
            readNoise: readNoise,
            shotNoise: shotNoise,
            eyePhotometric: eyePhotometric,
            useEyeND: useEyeND,
            eyeND: eyeND,
            useEyeAdaptation: useEyeAdaptation,
            eyeAdaptation: eyeAdaptation,
            diskHDF5Path: diskHDF5Path,
            outputPath: outputPath,
            taaSamples: taaSamples,
            scienceCertificationID: scienceCertificationID,
            mriSourceBinding: mriCommandSourceBinding
        )
    }

    private func processEnvironment(
        root: String,
        collisionsOut: String?,
        etaHistory: String?,
        previewFastMath: Bool = false
    ) -> [String: String] {
        var environment = ProcessInfo.processInfo.environment
        let guiPath = [
            environment["PATH"],
            "/opt/homebrew/bin",
            "/usr/local/bin",
            "/usr/bin",
            "/bin",
            "/usr/sbin",
            "/sbin",
            "/Applications/Xcode.app/Contents/Developer/usr/bin"
        ].compactMap { $0 }.joined(separator: ":")
        environment["PATH"] = guiPath
        environment["BH_PROJECT_ROOT"] = root
        // The cached-product contract binds the executable-adjacent metallib.
        // Do not let an inherited validation override make the later GUI render
        // load different GPU bytes than the pair accepted by binaryIsCurrent.
        environment.removeValue(forKey: "BH_METALLIB_PATH")
        if previewFastMath {
            environment["BH_BUILD_CONFIGURATION"] = "PreviewRelease"
            environment["BH_DERIVED_DATA_PATH"] =
                ProjectPaths.previewRendererDerivedDataPath(
                    environment: environment
                )
            environment["BH_ALLOW_PREVIEW_FAST_MATH"] = "1"
        } else {
            // Final render and every non-MRI preview remain on the scientific
            // safe/precise Release configuration even if the parent shell has
            // preview-only variables set.
            environment["BH_BUILD_CONFIGURATION"] = "Release"
            environment.removeValue(forKey: "BH_ALLOW_PREVIEW_FAST_MATH")
        }
        if let collisionsOut { environment["BH_COLLISIONS_OUT"] = collisionsOut }
        if let etaHistory {
            // Separate ETA history + no relay: avoids clashing with the final
            // render's file and trims the pipeline's per-launch bookkeeping.
            environment["BH_ETA_HISTORY"] = etaHistory
            environment["BH_ETA_RELAY"] = "none"
        }
        return environment
    }

    private func startProcess(plan: RenderCommandPlan) {
        guard plan.admissionError == nil else {
            resultStatus = plan.commandPreview
            logText = plan.commandPreview
            return
        }
        let process = Process()
        let pipe = Pipe()
        let readHandle = pipe.fileHandleForReading
        process.executableURL = URL(fileURLWithPath: "/bin/bash")
        process.arguments = [plan.executablePath] + plan.arguments
        process.currentDirectoryURL = plan.repositoryRoot
        process.environment = processEnvironment(root: plan.repositoryRoot.path, collisionsOut: nil, etaHistory: nil)
        process.standardOutput = pipe
        process.standardError = pipe

        runningProcess = process
        runningReadHandle = readHandle

        readHandle.readabilityHandler = { [weak self] handle in
            let data = handle.availableData
            guard !data.isEmpty, let text = String(data: data, encoding: .utf8) else { return }
            DispatchQueue.main.async {
                self?.appendLog(text)
                self?.updateProgress(from: text, plan: plan)
            }
        }

        process.terminationHandler = { [weak self] proc in
            readHandle.readabilityHandler = nil
            let data = readHandle.readDataToEndOfFile()
            let text = String(data: data, encoding: .utf8) ?? ""
            DispatchQueue.main.async {
                self?.finishProcess(plan: plan, status: proc.terminationStatus, trailingText: text)
            }
        }

        do {
            try process.run()
            progressFraction = max(progressFraction, 0.05)
            progressLabel = "Process started"
        } catch {
            isRunning = false
            runningProcess = nil
            runningReadHandle = nil
            runningRenderSourceID = nil
            runningRenderInputProvenance = nil
            resultImage = nil
            resultFrameSourceID = nil
            resultFrameInputProvenance = nil
            resultStatus = "Final render failed to start; previous output file was retained but is not displayed."
            progressFraction = 0
            progressLabel = "Failed to start"
            logText = "Failed to start render: \(error.localizedDescription)"
        }
    }

    private func appendLog(_ text: String) {
        logText += "\n" + text
    }

    private func finishProcess(plan: RenderCommandPlan, status: Int32, trailingText: String) {
        if !trailingText.isEmpty {
            appendLog(trailingText)
            updateProgress(from: trailingText, plan: plan)
        }
        let completedSourceID = runningRenderSourceID
        let completedInputProvenance = runningRenderInputProvenance
        isRunning = false
        runningProcess = nil
        runningReadHandle = nil
        runningRenderSourceID = nil
        runningRenderInputProvenance = nil
        if status == 0 {
            progressFraction = 1.0
            progressLabel = "Finished"
        } else {
            progressLabel = "Exited with status \(status)"
        }
        logText += "\nFinal render finished with status \(status)."
        if status == 0,
           completedSourceID == selectedSourceID,
           completedInputProvenance == renderInputProvenance {
            refreshResult(
                sourceID: completedSourceID,
                inputProvenance: completedInputProvenance
            )
        } else {
            resultImage = nil
            resultFrameSourceID = nil
            resultFrameInputProvenance = nil
            resultStatus = status == 0
                ? "Final render completed for a previously selected source/input; output file retained but hidden as stale."
                : "Final render failed with status \(status); previous output file retained but not displayed."
        }
        // A final render builds/refreshes the binary; refresh the preview too.
        requestPreviewRender()
    }

    private func updateProgress(from text: String, plan: RenderCommandPlan) {
        let lower = text.lowercased()
        let estimate = plan.progressEstimate
        let staged: [(String, Double, String)] = [
            ("build", estimate.buildEnd, "Building renderer"),
            ("render config", estimate.configEnd, "Resolving configuration"),
            ("trace", estimate.traceEnd, "Tracing rays"),
            ("collisions", estimate.traceEnd, "Writing ray data"),
            ("compose", estimate.composeEnd, "Composing presentation"),
            ("linear32", estimate.composeEnd, "Writing diagnostics"),
            ("output", min(0.96, estimate.outputEnd), "Writing output"),
            ("wrote", min(0.98, estimate.outputEnd), "Writing output")
        ]
        for (needle, fraction, label) in staged where lower.contains(needle) {
            if fraction > progressFraction {
                progressFraction = fraction
                progressLabel = label
            }
        }
        // Scene video sweep: "disk-time-sweep frame K t=..." per finished frame.
        if let frames = plan.sweepFrames, frames > 0,
           let range = text.range(of: #"disk-time-sweep frame (\d+) "#, options: [.regularExpression, .backwards]) {
            let digits = text[range].dropFirst("disk-time-sweep frame ".count).prefix { $0.isNumber }
            if let k = Int(digits) {
                let fraction = estimate.traceEnd + (0.99 - estimate.traceEnd) * Double(k + 1) / Double(frames)
                if fraction > progressFraction { progressFraction = fraction }
                progressLabel = "Frame \(k + 1) / \(frames)"
            }
        }
    }

    private func workLabel(for plan: RenderCommandPlan) -> String {
        let units = plan.progressEstimate.workUnits
        if units >= 1_000_000 {
            return String(format: "%.1fM work units", units / 1_000_000)
        }
        if units >= 1_000 {
            return String(format: "%.0fk work units", units / 1_000)
        }
        return String(format: "%.0f work units", units)
    }
}



// MARK: - Scene composer
//
// The composer mirrors the renderer's scene files (`--scene FILE.json`): a
// scene is a source preset (matter) plus physics, observer, interpreter and
// output flags.  The launcher builds the renderer argv itself, in the same
// shape a scene file expands to, and runs the Release renderer directly
// (tools/GargantuaLauncher/run_scene.sh).  "Start from" loads a scene file's
// expanded flags into the fields; "Save as scene" writes the fields back as a
// self-contained scene file.

enum ComposerPresentation: String, CaseIterable, Identifiable {
    case cinema = "Cinema"
    case eye = "Eye"
    case scientific = "Scientific"

    var id: String { rawValue }
    var flagValue: String {
        switch self {
        case .cinema: return "cinema"
        case .eye: return "eye"
        case .scientific: return "scientific"
        }
    }
}

enum ComposerLook: String, CaseIterable, Identifiable {
    case hdrRichBloom = "hdr-rich-bloom"
    case hdrRichMist = "hdr-rich-mist"
    case cinemaFilm = "cinema-film"
    case sensorFilmic = "sensor-filmic"
    case agx = "agx"
    case interstellar = "interstellar"
    case realistic = "realistic"
    case linear = "linear"

    var id: String { rawValue }
    var title: String {
        switch self {
        case .hdrRichBloom: return "HDR rich bloom"
        case .hdrRichMist: return "Cinema lens + mist filter"
        case .cinemaFilm: return "Cinema film"
        case .sensorFilmic: return "Sensor filmic"
        case .agx: return "AgX"
        case .interstellar: return "Interstellar"
        case .realistic: return "Realistic"
        case .linear: return "Linear"
        }
    }

    /// Lens and sensor are simulated; bloom and diffraction options do not apply.
    var isPhysicalCamera: Bool { self == .hdrRichMist || self == .cinemaFilm }

    static func from(_ value: String) -> ComposerLook? {
        switch value.lowercased() {
        case "hdr", "hdr-rich", "hdrrich", "hdr-rich-bloom": return .hdrRichBloom
        case "hdr-rich-mist": return .hdrRichMist
        case "cinema-film": return .cinemaFilm
        case "sensor", "sensor-filmic", "camera-filmic", "display-filmic": return .sensorFilmic
        case "agx", "filmic": return .agx
        case "interstellar": return .interstellar
        case "realistic", "natural", "observational": return .realistic
        case "none", "linear": return .linear
        default: return nil
        }
    }
}

enum ComposerSky: String, CaseIterable, Identifiable {
    case off = "Off"
    /// Catalog stars with a display-domain gain (interpreter, not physics).
    case catalogDisplay = "Catalog stars, display gain"
    /// Catalog stars at their physical radiance (no gain allowed).
    case skyAbsolute = "Catalog stars, absolute"

    var id: String { rawValue }
    var flagValue: String {
        switch self {
        case .off: return "off"
        case .catalogDisplay: return "stars"
        case .skyAbsolute: return "sky-absolute"
        }
    }
    /// Both catalog skies read the sky-star catalog file.
    var usesCatalog: Bool { self != .off }
}

enum ComposerResolution: String, CaseIterable, Identifiable {
    case p1080 = "1920 × 1080"
    case p1440 = "2560 × 1440"
    case p2160 = "3840 × 2160 (4K)"
    case custom = "Custom"

    var id: String { rawValue }
    var size: (Int, Int)? {
        switch self {
        case .p1080: return (1920, 1080)
        case .p1440: return (2560, 1440)
        case .p2160: return (3840, 2160)
        case .custom: return nil
        }
    }
    static func matching(_ w: Int, _ h: Int) -> ComposerResolution {
        allCases.first { $0.size.map { $0 == (w, h) } ?? false } ?? .custom
    }
}

/// A source preset the composer can render directly.
struct ComposerMatter: Identifiable, Hashable {
    enum Group: String { case data = "Data-backed", analytic = "Analytic" }
    let id: String
    let title: String
    let group: Group
    let status: String
    let summary: String
    /// Repo-relative preset (a scene file holding physics/data sections).
    let presetPath: String
    /// Flags run_pipeline adds for this source on top of its preset.
    let extraFlags: [String]
    let lockedMetric: String?
    let lockedSpin: Double?
    let needsLibrary: Bool

    static func catalog(manifestSources: [SourceModelOption]) -> [ComposerMatter] {
        func info(_ id: String) -> (String, String, String)? {
            manifestSources.first { $0.id == id }.map { ($0.title, $0.status, $0.summary) }
        }
        var list: [ComposerMatter] = [
            ComposerMatter(
                id: "mri-v2-surface", title: "MRI V2 surface (W13 data)", group: .data,
                status: "data-backed · not certified",
                summary: "Athena++ shearing-box time library (formal_time_v2) mapped onto a thin Kerr surface, realism profile 7. The library is built for spin 0.9, so spin is fixed.",
                presetPath: "scenes/presets/mri-v2-surface.json", extraFlags: [],
                lockedMetric: "kerr", lockedSpin: 0.9, needsLibrary: true
            ),
            ComposerMatter(
                id: "ks-thick-disk", title: "Thick MRI disk (4e10 Msun)", group: .analytic,
                status: "volume · not certified",
                summary: "Optically thick Kerr-Schild volume at 0.1 Eddington. Colour, thickness and the fading outer edge follow from mass, accretion rate and spin. Months per turn at real speed: videos need a higher speed.",
                presetPath: "scenes/presets/ks-thick-disk.json", extraFlags: [],
                lockedMetric: "kerr", lockedSpin: nil, needsLibrary: false
            )
        ]
        let analytic = [
            "canonical-visible-disk-v1", "thin-disk-visible-reference", "slim-disk-visible-v1",
            "cinematic-physical-disk-v1", "physics-constrained-cinematic-disk-v1",
            "grmhd-surrogate-disk-v1", "static-transfer-reference-v1", "mri-eddy-volume-v1",
        ]
        for id in analytic {
            let preset = "scenes/presets/source-models/\(id).json"
            guard FileManager.default.fileExists(
                atPath: ProjectPaths.repositoryRoot.appendingPathComponent(preset).path) else { continue }
            let meta = info(id)
            let eddy = id == "mri-eddy-volume-v1"
            list.append(ComposerMatter(
                id: id,
                title: meta?.0 ?? (eddy ? "MRI Eddy Volume (Kerr-Schild)" : id),
                group: .analytic,
                status: meta.map { "catalog \($0.1) · not certified" } ?? "volume · not certified",
                summary: meta?.2 ?? "MRI eddy dissipation field carried by a gray LTE vertical layer, integrated by backward transfer on the Kerr-Schild tracer.",
                presetPath: preset, extraFlags: ["--disk-mode", "thin"],
                lockedMetric: eddy ? "kerr" : nil, lockedSpin: nil, needsLibrary: false
            ))
        }
        return list
    }
}

enum ComposerExposure: String, CaseIterable, Identifiable {
    case auto = "Auto"
    case fixed = "Fixed"
    /// Aperture, shutter, ISO and ND filter set the exposure (cinema-film only, doc 33).
    case manual = "Manual"
    var id: String { rawValue }
}

/// Settings of the cinema-film camera. Shutter and ND matter in manual exposure only.
struct ComposerCameraSettings: Equatable {
    static let flags: Set<String> = ["--camera-f-number", "--camera-shutter", "--camera-iso", "--camera-nd"]
    var fNumber = "2"
    var shutter = "1/48"
    var iso = "400"
    var nd = "27.3"

    /// Seconds, from "1/48" or "0.02".
    static func seconds(_ text: String) -> Double? {
        let parts = text.split(separator: "/", omittingEmptySubsequences: false).map { Double($0.trimmingCharacters(in: .whitespaces)) }
        guard (1...2).contains(parts.count), let a = parts[0], let b = parts.count == 2 ? parts[1] : 1, a > 0, b > 0 else { return nil }
        return a / b
    }
}

struct ComposerState: Equatable {
    /// The scene file the fields were loaded from (for display and revert).
    var baseScene: String? = "scenes/w13_hero_1080p.json"
    var matterID = "mri-v2-surface"
    /// Flags of the loaded scene that are neither composer fields nor part of
    /// its matter preset; carried through verbatim.
    var sceneExtraFlags: [String] = []
    // Physics
    var metric = "kerr"
    var spin = 0.9
    var rcp = ""
    // Observer (the camera itself lives in the preview camera)
    var diskTime = 37.0
    // Interpreter
    var presentation: ComposerPresentation = .cinema
    var look: ComposerLook = .hdrRichBloom
    var exposure: ComposerExposure = .auto
    var camera = ComposerCameraSettings()
    var exposureValue = "5.383024248573065e-09"
    var bloomRadius: Double? = nil
    var diffractionOff = false
    var sky: ComposerSky = .off
    /// --sky-catalog-gain for the display-gain sky (renderer default 20).
    var skyGain = 20.0
    // Output
    var resolution: ComposerResolution = .p1080
    var customWidth = 1920
    var customHeight = 1080
    var supersample = 2
    var format: SceneOutputFormat = .png8
    var videoSeconds = 5.0
    var videoFPS = 30.0
    var speed = 1.0

    /// The film camera's fields replace camera flags carried over from the scene.
    var carriedFlags: [String] {
        guard isFilmCamera else { return sceneExtraFlags }
        return Composer.groups(sceneExtraFlags).filter { !ComposerCameraSettings.flags.contains($0.flag) }.flatMap { [$0.flag] + $0.values }
    }
    var isFilmCamera: Bool { presentation == .cinema && look == .cinemaFilm }
    /// Only the cinema-film camera has a manual mode; other looks fall back to auto.
    var activeExposure: ComposerExposure {
        if presentation == .eye || (exposure == .manual && !isFilmCamera) { return .auto }
        return exposure
    }

    var outputSize: (Int, Int) { resolution.size ?? (max(16, customWidth), max(16, customHeight)) }
}

/// Exact observer values: the scene's own strings until the camera is moved.
struct ComposerCamera {
    var camX: String
    var camY: String
    var camZ: String
    var fov: String
    var roll: String
    var flags: [String] {
        ["--camX", camX, "--camY", camY, "--camZ", camZ, "--fov", fov, "--roll", roll]
    }
}

enum Composer {
    /// Flags the composer owns; scene and preset values for these are read
    /// into the fields (or dropped, for output-run flags) instead of passed on.
    static let ownedFlags: Set<String> = [
        "--metric", "--spin", "--rcp", "--background", "--bg-stars", "--sky-catalog",
        "--sky-catalog-gain", "--bg-star-strength", "--bg-star-density", "--bg-nebula-strength",
        "--camX", "--camY", "--camZ", "--fov", "--roll", "--disk-time",
        "--look", "--presentation-mode", "--camera-model", "--eye-photometric",
        "--exposure-mode", "--exposure", "--camera-bloom-radius", "--camera-diffraction",
        "--width", "--height", "--downsample", "--tile-size", "--linear32-intermediate",
        "--disk-time-sweep", "--disk-time-sweep-seconds", "--disk-time-speed",
        "--disk-time-sweep-dir", "--video-out", "--video-fps",
        "--image-out", "--output", "--image-bit-depth", "--hdr-output", "--trace-hdr-direct",
    ]

    /// Mirror of ParamsBuilderRuntime.resolvePresetDefaults(preset:).roll.
    static func presetDefaultRoll(_ preset: String?) -> Double {
        switch (preset ?? "balanced").lowercased() {
        case "realistic", "natural", "observational": return -12
        case "eht": return 0
        default: return -18
        }
    }

    static func groups(_ tokens: [String]) -> [(flag: String, values: [String])] {
        RenderCommandPlanner.flagGroups(tokens)
    }

    static func notOwned(_ tokens: [String]) -> [String] {
        groups(tokens).filter { !ownedFlags.contains($0.flag) }.flatMap { [$0.flag] + $0.values }
    }

    /// The first value of every flag, with numbers in one form ("1" = "1.0").
    static func flagValues(_ tokens: [String]) -> [String: [String]] {
        Dictionary(groups(tokens).map { ($0.flag, $0.values.map { v in Double(v).map { String($0) } ?? v }) },
                   uniquingKeysWith: { first, _ in first })
    }

    static func fmt(_ v: Double) -> String {
        v == v.rounded() && abs(v) < 1e15 ? String(Int(v)) : String(format: "%.9g", v)
    }

    // MARK: argv

    /// Physics, observer and interpreter flags (everything but output).
    static func sceneFlags(
        _ s: ComposerState, matter: ComposerMatter?, camera: ComposerCamera,
        skyCatalog: String
    ) -> [String] {
        var a: [String] = []
        a += ["--metric", matter?.lockedMetric ?? s.metric]
        if (matter?.lockedMetric ?? s.metric) == "kerr" {
            a += ["--spin", fmt(matter?.lockedSpin ?? s.spin)]
        }
        let rcp = s.rcp.trimmingCharacters(in: .whitespaces)
        if !rcp.isEmpty { a += ["--rcp", rcp] }
        a += ["--background", s.sky.flagValue]
        if s.sky.usesCatalog { a += ["--sky-catalog", skyCatalog] }
        if s.sky == .catalogDisplay { a += ["--sky-catalog-gain", fmt(s.skyGain)] }
        a += camera.flags
        a += ["--disk-time", fmt(s.diskTime)]
        switch s.presentation {
        case .eye:
            a += ["--presentation-mode", "eye", "--camera-model", "eye", "--look", "realistic",
                  "--eye-photometric", "auto"]
        case .cinema:
            a += ["--presentation-mode", "cinema", "--look", s.look.rawValue]
            if !s.look.isPhysicalCamera, let r = s.bloomRadius { a += ["--camera-bloom-radius", fmt(r)] }
            if s.diffractionOff { a += ["--camera-diffraction", "0"] }
        case .scientific:
            a += ["--presentation-mode", "scientific", "--look", "linear"]
        }
        func trim(_ v: String) -> String { v.trimmingCharacters(in: .whitespaces) }
        if s.isFilmCamera { a += ["--camera-f-number", trim(s.camera.fNumber), "--camera-iso", trim(s.camera.iso)] }
        switch s.activeExposure {
        case .auto: break
        case .fixed: a += ["--exposure-mode", "fixed", "--exposure", trim(s.exposureValue)]
        case .manual:
            a += ["--exposure-mode", "photographic", "--camera-shutter", s.camera.shutter.filter { $0 != " " },
                  "--camera-nd", trim(s.camera.nd)]
        }
        return a
    }

    /// Output-size flags for a final render.
    static func sizeFlags(_ s: ComposerState) -> [String] {
        let (w, h) = s.outputSize
        let ss = max(1, s.supersample)
        var a = ["--width", String(w * ss), "--height", String(h * ss)]
        if ss > 1 { a += ["--downsample", String(ss)] }
        a += ["--tile-size", "64"]
        // Large stills compose from a 32-bit linear intermediate (as the 4K
        // hero scene does); the video sweep cannot use it.
        if !s.format.isVideo && w * ss >= 7680 { a += ["--linear32-intermediate"] }
        return a
    }

    static func videoFrameCount(_ s: ComposerState) -> Int {
        max(1, Int((s.videoSeconds * s.videoFPS).rounded()))
    }

    /// Format and file flags for a final render.
    static func formatFlags(_ s: ComposerState, outputPath: String) -> [String] {
        let base = (outputPath as NSString).deletingPathExtension
        var a: [String] = []
        switch s.format {
        case .png8: break
        case .png16: a += ["--image-bit-depth", "16"]
        case .png16HDR: a += ["--image-bit-depth", "16", "--hdr-output", "pq"]
        case .videoSDR, .videoHDR:
            // The renderer times the sweep from the black-hole mass: the disk
            // turns at its real rate times `speed`, from --disk-time.
            a += [
                "--trace-hdr-direct", "off",
                "--disk-time-sweep-seconds", fmt(Double(videoFrameCount(s)) / s.videoFPS),
                "--disk-time-speed", fmt(s.speed),
                "--disk-time-sweep-dir", base + "_frames",
                "--video-out", base + ".mp4",
                "--video-fps", fmt(s.videoFPS),
            ]
            if s.format == .videoHDR { a += ["--hdr-output", "pq"] }
        }
        a += ["--output", base + ".collisions.bin", "--image-out", outputPath]
        return a
    }

    static func admissionError(
        _ s: ComposerState, matter: ComposerMatter?, libraryPath: String,
        skyCatalog: String, outputPath: String, matterError: String?
    ) -> String? {
        guard let matter else { return "unknown matter model" }
        if let matterError { return matterError }
        if matter.needsLibrary && !FileManager.default.isReadableFile(atPath: libraryPath) {
            return "MRI V2 library not found: \(libraryPath) (set it under Advanced)"
        }
        if !outputPath.lowercased().hasSuffix(".png") {
            return "output path must end in .png (videos are written next to it as .mp4)"
        }
        if s.sky.usesCatalog && !FileManager.default.isReadableFile(atPath: skyCatalog) {
            return "sky catalog not found: \(skyCatalog)"
        }
        if s.isFilmCamera {
            func number(_ v: String) -> Double? { Double(v.trimmingCharacters(in: .whitespaces)) }
            if !(number(s.camera.fNumber).map { (2...22).contains($0) } ?? false) { return "aperture must be f/2 to f/22" }
            if !(number(s.camera.iso).map { (100...25600).contains($0) } ?? false) { return "ISO must be 100 to 25600" }
            if s.activeExposure == .manual {
                if ComposerCameraSettings.seconds(s.camera.shutter) == nil { return "shutter must be a time such as 1/48 or 0.02" }
                if !(number(s.camera.nd).map { (0...40).contains($0) } ?? false) { return "ND filter must be 0 to 40 stops" }
            }
        }
        if s.activeExposure == .fixed,
           !(Double(s.exposureValue.trimmingCharacters(in: .whitespaces)).map { $0 > 0 && $0.isFinite } ?? false) {
            return "fixed exposure must be a positive number"
        }
        let rcp = s.rcp.trimmingCharacters(in: .whitespaces)
        if !rcp.isEmpty, !(Double(rcp).map { $0 > 0 } ?? false) {
            return "disk outer radius must be a positive number (or empty for the default)"
        }
        return nil
    }

    // MARK: Scene files

    /// Section dictionaries of a scene file merged over its `extends` chain
    /// (raw JSON values, `${VAR}` left unexpanded).
    static func rawSections(_ path: String) -> [String: [String: Any]] {
        var out: [String: [String: Any]] = [:]
        func load(_ p: String, depth: Int) {
            guard depth < 8, let data = FileManager.default.contents(atPath: p),
                  let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
            let dir = (p as NSString).deletingLastPathComponent
            var ext: [String] = []
            if let s = root["extends"] as? String { ext = [s] }
            if let a = root["extends"] as? [String] { ext = a }
            for e in ext { load(e.hasPrefix("/") ? e : (dir as NSString).appendingPathComponent(e), depth: depth + 1) }
            for section in SceneSections.all {
                for (k, v) in (root[section] as? [String: Any]) ?? [:] { out[section, default: [:]][k] = v }
            }
        }
        load(path, depth: 0)
        return out
    }

    /// Basenames of every file in a scene's `extends` chain.
    static func extendsChain(_ path: String) -> [String] {
        var names: [String] = []
        func walk(_ p: String, depth: Int) {
            guard depth < 8, let data = FileManager.default.contents(atPath: p),
                  let root = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return }
            let dir = (p as NSString).deletingLastPathComponent
            var ext: [String] = []
            if let s = root["extends"] as? String { ext = [s] }
            if let a = root["extends"] as? [String] { ext = a }
            for e in ext {
                let full = e.hasPrefix("/") ? e : (dir as NSString).appendingPathComponent(e)
                names.append((full as NSString).lastPathComponent)
                walk(full, depth: depth + 1)
            }
        }
        walk(path, depth: 0)
        return names
    }

    /// A self-contained scene file for the current composition: the matter
    /// preset's own physics/data (raw, `${VAR}` kept) plus every field.
    static func sceneDocument(
        name: String, _ s: ComposerState, matter: ComposerMatter, camera: ComposerCamera
    ) -> [String: Any] {
        let preset = rawSections(ProjectPaths.repositoryRoot.appendingPathComponent(matter.presetPath).path)
        func value(_ v: String) -> Any {
            if let i = Int(v) { return i }
            if let d = Double(v) { return d }
            return v
        }
        func put(_ flags: [String], into dict: inout [String: Any]) {
            for g in groups(flags) {
                let key = String(g.flag.dropFirst(2))
                dict[key] = g.values.isEmpty ? true : value(g.values.joined(separator: " "))
            }
        }
        var physics: [String: Any] = [:]
        for (k, v) in preset["physics"] ?? [:] where !ownedFlags.contains("--" + k) { physics[k] = v }
        put(matter.extraFlags + s.carriedFlags, into: &physics)
        let sceneFlags = sceneFlags(s, matter: matter, camera: camera, skyCatalog: "${BH_SKY_CATALOG}")
        var observer: [String: Any] = [:]
        var interpreter: [String: Any] = [:]
        let observerKeys: Set<String> = ["--camX", "--camY", "--camZ", "--fov", "--roll", "--disk-time"]
        let physicsKeys: Set<String> = ["--metric", "--spin", "--rcp", "--background", "--sky-catalog"]
        for g in groups(sceneFlags) {
            let key = String(g.flag.dropFirst(2))
            let v: Any = g.values.isEmpty ? true : value(g.values.joined(separator: " "))
            if observerKeys.contains(g.flag) { observer[key] = v }
            else if physicsKeys.contains(g.flag) { physics[key] = v }
            else { interpreter[key] = v }
        }
        var output: [String: Any] = [:]
        var still = s
        if still.format.isVideo { still.format = .png8 }
        put(sizeFlags(still), into: &output)
        var doc: [String: Any] = [
            "scene": name,
            "notes": "Saved from the Gargantua launcher composer (matter: \(matter.title)). Output format and video length are chosen at render time.",
            "physics": physics, "observer": observer, "interpreter": interpreter, "output": output,
        ]
        if let data = preset["data"], !data.isEmpty { doc["data"] = data }
        return doc
    }
}

enum SceneSections {
    static let all = ["physics", "observer", "interpreter", "output", "data"]
}

enum LauncherWorkflow: String, CaseIterable, Identifiable {
    case composer = "Composer"
    case classic = "Classic"
    var id: String { rawValue }
}
