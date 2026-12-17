import Foundation

struct MRICommandSourceBinding: Equatable, Sendable {
    let selectedSourcePath: String
    let validatedSourceSHA256: String
    let currentSourceSHA256: String
    let runIdentitySHA256: String?
    let atlasFirstFrame: String?
    let atlasManifest: String?
    let trustedBootstrap: Bool
    let validatedArtifactFingerprint: String
    let currentArtifactFingerprint: String
}

struct RenderCommandInputs {
    let source: SourceModelOption
    let blackHoleMetric: BlackHoleMetric
    let spin: Double
    let observerMode: ObserverMode
    let renderIntentID: String
    let quality: RenderQuality
    let aspect: OutputAspect
    let customWidth: Int
    let customHeight: Int
    let outputWidth: Int
    let outputHeight: Int
    let ssaa: RenderSampling
    let noBuild: Bool
    let rayBundleMode: RayBundleMode
    let rayBundleJacobianStrength: Double
    let rayBundleFootprintClamp: Double
    let useCustomCamera: Bool
    let camX: Double
    let camY: Double
    let camZ: Double
    let fov: Double
    let roll: Double
    let exposureProgram: CameraExposureProgram
    let exposureEV: Double
    let enableColorGrade: Bool
    let allowExperimentalCinematicControls: Bool
    let enableCinematicEffects: Bool
    let enableDepthOfField: Bool
    let flareStrength: Double
    let diffractionStrength: Double
    let fNumber: Double
    let iso: Double
    let shutter: String
    let focusDepth: Double
    let motionBlurSamples: Int
    let motionBlurTimeLapse: Double
    let cameraPhotonNoise: CameraPhotonNoiseMode
    let cameraPhotonScale: Double
    let psfSigma: Double
    let readNoise: Double
    let shotNoise: Double
    let eyePhotometric: EyePhotometricMode
    let useEyeND: Bool
    let eyeND: Double
    let useEyeAdaptation: Bool
    let eyeAdaptation: Double
    let diskHDF5Path: String
    let outputPath: String
    let taaSamples: Int
    /// Independent evidence request. This is deliberately not a camera output
    /// intent and therefore cannot be satisfied by choosing RAW/linear output.
    var scienceCertificationID: String = "off"
    /// Set only after an off-MainActor, exact SHA-256 verification of the
    /// currently selected MRI source. A default keeps non-MRI call sites terse.
    var mriSourceBinding: MRICommandSourceBinding? = nil
}

struct RenderProgressEstimate {
    let workUnits: Double
    let buildEnd: Double
    let configEnd: Double
    let traceEnd: Double
    let composeEnd: Double
    let outputEnd: Double
}

struct RenderCommandPlan {
    let executablePath: String
    let repositoryRoot: URL
    let arguments: [String]
    let outputPath: String
    let progressEstimate: RenderProgressEstimate
    var admissionError: String? = nil
    /// Frame count of a scene video sweep (progress reads its frame lines).
    var sweepFrames: Int? = nil

    var rawBufferPath: String {
        outputPath + ".raw.linear32f32"
    }

    var sensorRawBufferPath: String {
        outputPath + ".bayer-rggb-f32.raw"
    }

    var commandPreview: String {
        if let admissionError {
            return "[Render admission rejected: \(admissionError)]"
        }
        return ([executablePath] + arguments)
            .map(Self.shellQuoted).joined(separator: " ")
    }

    private static func shellQuoted(_ value: String) -> String {
        if value.range(of: #"[^A-Za-z0-9_@%+=:,./-]"#, options: .regularExpression) == nil {
            return value
        }
        return "'" + value.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }
}

enum RenderCommandPlanner {
    static func plan(for inputs: RenderCommandInputs) -> RenderCommandPlan {
        let size = inputs.aspect.size(customWidth: inputs.customWidth, customHeight: inputs.customHeight)
        return plan(
            for: inputs,
            outputPath: inputs.outputPath,
            width: size.width,
            height: size.height,
            ssaa: inputs.ssaa,
            quality: inputs.quality,
            includeRawSidecars: true,
            temporalAASamples: inputs.taaSamples,
            interactivePreview: false
        )
    }

    /// Same renderer as the final output, just smaller — used for the live
    /// interactive preview so its physics / disk model / colour match exactly.
    static func previewPlan(for inputs: RenderCommandInputs, width: Int, height: Int, output: String) -> RenderCommandPlan {
        plan(
            for: inputs,
            outputPath: output,
            width: max(16, width),
            height: max(16, height),
            ssaa: .one,
            quality: .preview,
            includeRawSidecars: false,
            temporalAASamples: 1,
            interactivePreview: true
        )
    }

    /// Admission checks that do not inspect mutable source artifacts. The GUI
    /// calls this before an MRI re-hash so an invalid presentation or blocked
    /// certification cannot trigger preparation, build, or render work.
    static func preflightAdmissionError(
        for inputs: RenderCommandInputs,
        interactivePreview: Bool
    ) -> String? {
        switch inputs.renderIntentID {
        case "raw-like", "rendered", "cinematic":
            break
        default:
            return "unknown camera output intent '\(inputs.renderIntentID)'; no presentation fallback is permitted"
        }

        switch inputs.scienceCertificationID {
        case "off":
            return nil
        case "paper-grade-scoped":
            if interactivePreview {
                return "Paper-grade scoped certification is unavailable: interactive preview and PreviewRelease are non-evidentiary; the tracked scientific-promotion ledger is BLOCKED and no scoped claim is currently admitted"
            }
            return "Paper-grade scoped certification is unavailable: the tracked scientific-promotion ledger is BLOCKED and no scoped claim is currently admitted across required source, transfer/geodesic, observer/camera, and exact Release-product evidence"
        default:
            return "unknown science certification '\(inputs.scienceCertificationID)'; no certification fallback is permitted"
        }
    }

    private static func plan(
        for inputs: RenderCommandInputs,
        outputPath: String,
        width: Int,
        height: Int,
        ssaa: RenderSampling,
        quality: RenderQuality,
        includeRawSidecars: Bool,
        temporalAASamples: Int,
        interactivePreview: Bool
    ) -> RenderCommandPlan {
        if let reason = preflightAdmissionError(
            for: inputs,
            interactivePreview: interactivePreview
        ) {
            return rejectedPlan(
                inputs: inputs,
                outputPath: outputPath,
                width: width,
                height: height,
                ssaa: ssaa,
                quality: quality,
                reason: reason
            )
        }
        var args: [String] = []
        args.append(contentsOf: inputs.source.args)
        if let sourceProfile = intrinsicSourceRealismProfile(inputs) {
            // Source formation is owned by the selected source model. Observer,
            // camera, and presentation intent may only alter downstream
            // interpretation, so bind the source profile before those options.
            args.append(contentsOf: ["--realism-profile", sourceProfile])
        }
        let resolvedSourcePath = effectiveDiskHDF5Path(inputs)
        if inputs.source.id == "mri-shearing-box-disk-v1" {
            guard let binding = validatedMRIBinding(
                inputs.mriSourceBinding,
                resolvedSourcePath: resolvedSourcePath
            ) else {
                return rejectedPlan(
                    inputs: inputs,
                    outputPath: outputPath,
                    width: width,
                    height: height,
                    ssaa: ssaa,
                    quality: quality,
                    reason: "current source path/SHA-256/run identity is not the just-validated MRI binding"
                )
            }
            guard let firstFrame = binding.atlasFirstFrame else {
                return rejectedPlan(
                    inputs: inputs,
                    outputPath: outputPath,
                    width: width,
                    height: height,
                    ssaa: ssaa,
                    quality: quality,
                    reason: "MRI admission requires a content-addressed schema-v3 atlas"
                )
            }
            args.append(contentsOf: ["--disk-atlas", firstFrame])
            if let manifest = binding.atlasManifest {
                args.append(contentsOf: ["--disk-atlas-stack", manifest])
            }
        } else if inputs.source.requiresDiskHDF5 ?? false,
                  let sourcePath = resolvedSourcePath {
            args.append(contentsOf: ["--disk-hdf5", sourcePath])
        }
        if inputs.source.id == "mri-shearing-box-disk-v1" && quality == .preview {
            // GUI-only bounded preview envelope. The fast warm profile
            // multiplies h by four and divides maxSteps by four. This remains
            // separate from scientific CLI/final defaults and is not a
            // convergence claim; the strict fast/full terminal-ledger validator
            // must independently pass before this path can be called render-safe.
            args.append(contentsOf: ["--maxSteps", "1600", "--h", "0.02"])
        }
        args.append(contentsOf: ["--quality", quality.rawValue])

        args.append(contentsOf: ["--width", "\(width)", "--height", "\(height)"])
        args.append(contentsOf: ["--ssaa", ssaa.rawValue])

        // Sub-pixel-jitter temporal AA. Only the final render requests N>1; the
        // live preview always passes 1 (see `previewPlan`) so it stays fast.
        // Skipped for the scientific raw-like intent, whose pixels must stay an
        // unfiltered single-sample readout.
        if temporalAASamples > 1 && inputs.renderIntentID != "raw-like" {
            args.append(contentsOf: ["--taa-samples", "\(temporalAASamples)"])
        }

        switch inputs.blackHoleMetric {
        case .schwarzschild:
            args.append(contentsOf: ["--metric", "schwarzschild", "--spin", "0"])
        case .kerr:
            args.append(contentsOf: ["--metric", "kerr", "--spin", formatted(inputs.spin)])
        }
        appendRayBundleArguments(inputs, to: &args)
        if inputs.useCustomCamera {
            args.append(contentsOf: [
                "--camX", formatted(inputs.camX),
                "--camY", formatted(inputs.camY),
                "--camZ", formatted(inputs.camZ),
                "--fov", formatted(inputs.fov),
                "--roll", formatted(inputs.roll)
            ])
        }

        switch inputs.observerMode {
        case .eye:
            args.append(contentsOf: eyeArguments(inputs))
        case .camera:
            args.append(contentsOf: cameraArguments(inputs, outputPath: outputPath, includeRawSidecars: includeRawSidecars))
        }

        if inputs.noBuild {
            args.append("--no-build")
        }
        args.append(contentsOf: ["--output", outputPath])
        return RenderCommandPlan(
            executablePath: ProjectPaths.runPipelineURL.path,
            repositoryRoot: ProjectPaths.repositoryRoot,
            arguments: args,
            outputPath: outputPath,
            progressEstimate: progressEstimate(
                width: width,
                height: height,
                ssaa: ssaa,
                quality: quality,
                rayBundleMode: inputs.rayBundleMode,
                noBuild: inputs.noBuild
            )
        )
    }

    private static func validatedMRIBinding(
        _ value: MRICommandSourceBinding?,
        resolvedSourcePath: String?
    ) -> MRICommandSourceBinding? {
        guard let value,
              let resolvedSourcePath,
              validSHA256(value.validatedSourceSHA256),
              validSHA256(value.currentSourceSHA256),
              value.validatedSourceSHA256.lowercased()
                == value.currentSourceSHA256.lowercased(),
              validSHA256(value.validatedArtifactFingerprint),
              validSHA256(value.currentArtifactFingerprint),
              value.validatedArtifactFingerprint.lowercased()
                == value.currentArtifactFingerprint.lowercased() else {
            return nil
        }
        let selected = URL(fileURLWithPath: value.selectedSourcePath)
            .standardizedFileURL.resolvingSymlinksInPath().path
        let resolved = URL(fileURLWithPath: resolvedSourcePath)
            .standardizedFileURL.resolvingSymlinksInPath().path
        guard selected == resolved else { return nil }
        let hasFirst = value.atlasFirstFrame != nil
        let hasManifest = value.atlasManifest != nil
        guard hasFirst else { return nil }
        if value.trustedBootstrap {
            guard ProjectPaths.isBundledMRISnapshot(selected),
                  value.runIdentitySHA256 == nil,
                  hasFirst, hasManifest else { return nil }
        } else {
            guard !ProjectPaths.isBundledMRISnapshot(selected),
                  validSHA256(value.runIdentitySHA256) else { return nil }
        }
        return value
    }

    private static func validSHA256(_ value: String?) -> Bool {
        guard let value,
              value.count == 64,
              value.allSatisfy({ $0.isHexDigit }) else { return false }
        return true
    }

    private static func rejectedPlan(
        inputs: RenderCommandInputs,
        outputPath: String,
        width: Int,
        height: Int,
        ssaa: RenderSampling,
        quality: RenderQuality,
        reason: String
    ) -> RenderCommandPlan {
        RenderCommandPlan(
            executablePath: ProjectPaths.runPipelineURL.path,
            repositoryRoot: ProjectPaths.repositoryRoot,
            arguments: [],
            outputPath: outputPath,
            progressEstimate: progressEstimate(
                width: width,
                height: height,
                ssaa: ssaa,
                quality: quality,
                rayBundleMode: inputs.rayBundleMode,
                noBuild: inputs.noBuild
            ),
            admissionError: reason
        )
    }

    fileprivate static func progressEstimate(
        width: Int,
        height: Int,
        ssaa: RenderSampling,
        quality: RenderQuality,
        rayBundleMode: RayBundleMode,
        noBuild: Bool
    ) -> RenderProgressEstimate {
        let ssaaFactor = Double(Int(ssaa.rawValue) ?? 1)
        let qualityFactor = quality == .hq ? 1.8 : 1.0
        let bundleFactor: Double
        switch rayBundleMode {
        case .off: bundleFactor = 1.0
        case .on: bundleFactor = 4.0
        case .jacobian: bundleFactor = 5.5
        }
        let traceWork = Double(max(width, 1) * max(height, 1)) * ssaaFactor * ssaaFactor * qualityFactor * bundleFactor
        let composeWork = Double(max(width, 1) * max(height, 1)) * ssaaFactor * ssaaFactor * 0.28
        let outputWork = Double(max(width, 1) * max(height, 1)) * 0.04
        let buildWork = noBuild ? traceWork * 0.015 : max(traceWork * 0.18, 800_000)
        let configWork = max(traceWork * 0.025, 60_000)
        let total = max(buildWork + configWork + traceWork + composeWork + outputWork, 1)
        let buildEnd = buildWork / total
        let configEnd = (buildWork + configWork) / total
        let traceEnd = (buildWork + configWork + traceWork) / total
        let composeEnd = (buildWork + configWork + traceWork + composeWork) / total
        return RenderProgressEstimate(
            workUnits: total,
            buildEnd: buildEnd,
            configEnd: configEnd,
            traceEnd: traceEnd,
            composeEnd: composeEnd,
            outputEnd: 1.0
        )
    }

    private static func effectiveDiskHDF5Path(_ inputs: RenderCommandInputs) -> String? {
        ProjectPaths.resolvedSourceDataPath(for: inputs.source, explicitPath: inputs.diskHDF5Path)
    }

    private static func appendRayBundleArguments(_ inputs: RenderCommandInputs, to args: inout [String]) {
        guard inputs.rayBundleMode != .off else { return }
        args.append(contentsOf: ["--ray-bundle", inputs.rayBundleMode.rawValue])
        if inputs.rayBundleMode == .jacobian {
            args.append(contentsOf: [
                "--ray-bundle-jacobian-strength", formatted(inputs.rayBundleJacobianStrength),
                "--ray-bundle-footprint-clamp", formatted(inputs.rayBundleFootprintClamp)
            ])
        }
    }

    private static func eyeArguments(_ inputs: RenderCommandInputs) -> [String] {
        var args = [
            "--presentation", "eye",
            "--camera-model", "eye",
            "--look", "realistic"
        ]
        // Legacy/custom entries without a source-owned profile retain the old
        // explicit fallback. Public source models are already bound in plan().
        if intrinsicSourceRealismProfile(inputs) == nil {
            args.append(contentsOf: ["--realism-profile", "physical"])
        }
        args.append(contentsOf: ["--eye-photometric", inputs.eyePhotometric.rawValue])
        if inputs.useEyeND {
            args.append(contentsOf: ["--eye-nd", formatted(inputs.eyeND)])
        }
        if inputs.useEyeAdaptation {
            args.append(contentsOf: ["--eye-adaptation", formatted(inputs.eyeAdaptation)])
        }
        return args
    }

    private static func cameraArguments(_ inputs: RenderCommandInputs, outputPath: String, includeRawSidecars: Bool) -> [String] {
        switch inputs.renderIntentID {
        case "raw-like":
            return rawLikeCameraArguments(outputPath: outputPath, includeSidecars: includeRawSidecars)
        case "rendered", "cinematic":
            break
        default:
            // `preflightAdmissionError` rejects this before any argv is formed.
            // Keep this branch explicit so a future direct caller cannot silently
            // reinterpret an unknown value as camera-rendered.
            return []
        }

        let isCinematic = inputs.renderIntentID == "cinematic"
        var args: [String] = [
            "--presentation", isCinematic ? "cinema" : "camera-rendered",
            "--camera-model", "cinematic"
        ]
        args.append(contentsOf: exposureArguments(inputs))

        if isCinematic {
            args.append(contentsOf: [
                "--camera-profile", "cinema-digital",
                "--look", inputs.enableColorGrade ? "sensor-filmic" : "linear",
                "--camera-flare", formatted((inputs.allowExperimentalCinematicControls && inputs.enableCinematicEffects) ? inputs.flareStrength : 0.0),
                "--camera-dof-strength", formatted((inputs.allowExperimentalCinematicControls && inputs.enableDepthOfField) ? 1.0 : 0.0),
                "--camera-aperture-blades", "7"
            ])
            if intrinsicSourceRealismProfile(inputs) == nil {
                args.append(contentsOf: ["--realism-profile", "cinematic"])
            }
        } else {
            args.append(contentsOf: [
                "--camera-profile", "full-frame",
                "--look", inputs.enableColorGrade ? "agx" : "linear",
                "--camera-flare", formatted((inputs.allowExperimentalCinematicControls && inputs.enableCinematicEffects) ? inputs.flareStrength : 0.0),
                "--camera-dof-strength", formatted((inputs.allowExperimentalCinematicControls && inputs.enableDepthOfField) ? 0.6 : 0.0)
            ])
            if intrinsicSourceRealismProfile(inputs) == nil {
                args.append(contentsOf: ["--realism-profile", "observational"])
            }
        }
        args.append(contentsOf: opticalAndSensorArguments(inputs))
        return args
    }

    /// Source-side profiles are selected by the manifest's source contract,
    /// not by observer or display intent. Every public source declares one;
    /// nil is reserved for legacy/custom entries that retain intent fallbacks.
    private static func intrinsicSourceRealismProfile(_ inputs: RenderCommandInputs) -> String? {
        inputs.source.intrinsicRealismProfile
    }

    private static func exposureArguments(_ inputs: RenderCommandInputs) -> [String] {
        switch inputs.exposureProgram {
        case .manual:
            return [
                "--exposure-mode", "photographic",
                "--camera-f-number", formatted(inputs.fNumber),
                "--camera-shutter", inputs.shutter,
                "--camera-iso", formatted(inputs.iso),
                "--photographic-calibration", "photometric"
            ]
        case .auto:
            return [
                "--exposure-mode", "auto",
                "--camera-f-number", formatted(inputs.fNumber),
                "--camera-iso", formatted(inputs.iso)
            ]
        case .aperturePriority:
            return [
                "--exposure-mode", "auto",
                "--exposure-ev", formatted(inputs.exposureEV),
                "--camera-f-number", formatted(inputs.fNumber),
                "--camera-iso", formatted(inputs.iso)
            ]
        case .shutterPriority:
            return [
                "--exposure-mode", "auto",
                "--exposure-ev", formatted(inputs.exposureEV),
                "--camera-shutter", inputs.shutter,
                "--camera-iso", formatted(inputs.iso)
            ]
        case .fixedEV:
            return [
                "--exposure-mode", "fixed",
                "--exposure-ev", formatted(inputs.exposureEV)
            ]
        }
    }

    private static func opticalAndSensorArguments(_ inputs: RenderCommandInputs) -> [String] {
        var args: [String] = [
            "--camera-diffraction", formatted(inputs.diffractionStrength),
            "--camera-psf-sigma", formatted(inputs.psfSigma),
            "--camera-read-noise", formatted(inputs.readNoise),
            "--camera-shot-noise", formatted(inputs.shotNoise),
            "--camera-photon-noise", inputs.cameraPhotonNoise.rawValue,
            "--camera-photon-scale", formatted(inputs.cameraPhotonScale)
        ]
        if inputs.allowExperimentalCinematicControls && inputs.enableDepthOfField {
            args.append(contentsOf: ["--camera-focus-depth", formatted(inputs.focusDepth)])
        }
        if inputs.motionBlurSamples > 1 {
            args.append(contentsOf: [
                "--motion-blur-samples", "\(min(max(inputs.motionBlurSamples, 1), 64))",
                "--motion-blur-time-lapse", formatted(inputs.motionBlurTimeLapse)
            ])
        }
        return args
    }

    private static func rawLikeCameraArguments(outputPath: String, includeSidecars: Bool) -> [String] {
        var args = [
            "--presentation", "camera-raw",
            "--camera-model", "legacy",
            "--camera-profile", "ideal",
            "--look", "linear",
            "--exposure-mode", "fixed",
            "--exposure-ev", "0",
            "--camera-psf-sigma", "0",
            "--camera-read-noise", "0",
            "--camera-shot-noise", "0",
            "--camera-flare", "0",
            "--camera-dof-strength", "0",
            "--background", "off"
        ]
        if includeSidecars {
            args.append(contentsOf: [
                "--hdr-intermediate",
                "--hdr-out", outputPath + ".raw.linear32f32",
                "--camera-raw-out", outputPath + ".bayer-rggb-f32.raw"
            ])
        }
        return args
    }

    fileprivate static func formatted(_ value: Double) -> String {
        String(format: "%.4g", value)
    }
}

// MARK: - Scene-file renders (Scene panel)

enum SceneOutputFormat: String, CaseIterable, Identifiable {
    case png8 = "PNG 8-bit"
    case png16 = "PNG 16-bit"
    case png16HDR = "PNG 16-bit HDR10"
    case videoSDR = "Video 10-bit SDR"
    case videoHDR = "Video HDR10"

    var id: String { rawValue }
    var isVideo: Bool { self == .videoSDR || self == .videoHDR }
    var isHDR: Bool { self == .png16HDR || self == .videoHDR }
}

enum SceneLookOverride: String, CaseIterable, Identifiable {
    case sceneDefault = "Scene default"
    case hdrRichBloom = "hdr-rich-bloom"
    case sensorFilmic = "sensor-filmic"
    case agx = "agx"
    case realistic = "realistic"
    case linear = "linear"

    var id: String { rawValue }
    var flagValue: String? { self == .sceneDefault ? nil : rawValue }
}

enum SceneBackgroundOverride: String, CaseIterable, Identifiable {
    case sceneDefault = "Scene default"
    case off = "Off"
    case stars = "Stars (display)"
    case skyAbsolute = "Sky, absolute radiance"

    var id: String { rawValue }
    var flagValue: String? {
        switch self {
        case .sceneDefault: return nil
        case .off: return "off"
        case .stars: return "stars"
        case .skyAbsolute: return "sky-absolute"
        }
    }
}

struct SceneRenderInputs {
    var sceneFile: String
    var outputPath: String
    var format: SceneOutputFormat
    var videoSeconds: Double
    var videoFPS: Double
    var videoStartTime: Double
    /// Disk time (the renderer's --disk-time units) per second of video.
    var diskTimePerSecond: Double
    var look: SceneLookOverride
    /// nil keeps the scene's bloom radius.
    var bloomRadius: Double?
    var diffractionOff: Bool
    /// nil keeps the scene's exposure.
    var fixedExposure: String?
    var background: SceneBackgroundOverride
    var mriLibraryPath: String
    var skyCatalogPath: String
    var build: Bool
}

extension RenderCommandPlanner {
    /// W13 hero real time: one 30 fps frame is 0.0475758 disk-time units.
    static let w13RealTimeDiskTimePerSecond = 0.0475758 * 30.0

    static var sceneScriptPath: String {
        ProjectPaths.repositoryRoot
            .appendingPathComponent("tools/GargantuaLauncher/run_scene.sh").path
    }

    /// Scene files in scenes/ (not the presets), repo-relative.
    static func availableSceneFiles() -> [String] {
        let dir = ProjectPaths.repositoryRoot.appendingPathComponent("scenes")
        let names = (try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? []
        return names.filter { $0.hasSuffix(".json") }.sorted().map { "scenes/" + $0 }
    }

    /// Keys of the scene file itself (not its presets), sections merged.
    static func sceneTopLevelKeys(_ sceneFile: String) -> [String: Any] {
        let url = sceneFile.hasPrefix("/")
            ? URL(fileURLWithPath: sceneFile)
            : ProjectPaths.repositoryRoot.appendingPathComponent(sceneFile)
        guard let data = try? Data(contentsOf: url),
              let doc = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return [:] }
        var keys: [String: Any] = [:]
        for section in ["physics", "observer", "interpreter", "output", "data"] {
            for (k, v) in (doc[section] as? [String: Any]) ?? [:] { keys[k] = v }
        }
        return keys
    }

    static func sceneVideoFrameCount(_ s: SceneRenderInputs) -> Int {
        max(1, Int((s.videoSeconds * s.videoFPS).rounded()))
    }

    static func scenePlan(for s: SceneRenderInputs) -> RenderCommandPlan {
        let keys = sceneTopLevelKeys(s.sceneFile)
        let width = (keys["width"] as? NSNumber)?.intValue ?? 3840
        let height = (keys["height"] as? NSNumber)?.intValue ?? 2160
        let ds = max((keys["downsample"] as? NSNumber)?.intValue ?? 1, 1)
        let outW = width / ds, outH = height / ds
        let estimate = progressEstimate(
            width: outW, height: outH,
            ssaa: RenderSampling(rawValue: "\(ds)") ?? .one,
            quality: .hq, rayBundleMode: .off, noBuild: !s.build
        )
        func reject(_ reason: String) -> RenderCommandPlan {
            RenderCommandPlan(executablePath: sceneScriptPath, repositoryRoot: ProjectPaths.repositoryRoot,
                              arguments: [], outputPath: s.outputPath, progressEstimate: estimate,
                              admissionError: reason)
        }
        let sceneURL = s.sceneFile.hasPrefix("/")
            ? URL(fileURLWithPath: s.sceneFile)
            : ProjectPaths.repositoryRoot.appendingPathComponent(s.sceneFile)
        guard FileManager.default.fileExists(atPath: sceneURL.path) else {
            return reject("scene file not found: \(s.sceneFile)")
        }
        guard s.outputPath.lowercased().hasSuffix(".png") else {
            return reject("scene output path must end in .png (videos are written next to it as .mp4)")
        }
        guard FileManager.default.isReadableFile(atPath: s.mriLibraryPath) else {
            return reject("MRI V2 library not found: \(s.mriLibraryPath)")
        }
        if keys["disk-time-sweep"] != nil && !s.format.isVideo {
            return reject("this scene is a video scene (it sets disk-time-sweep); choose a video format")
        }
        if s.format.isVideo && (keys["linear32-intermediate"] as? Bool) == true {
            return reject("this scene sets linear32-intermediate, which the video sweep cannot use; use a 1080p or video scene")
        }
        if s.background == .skyAbsolute && !FileManager.default.isReadableFile(atPath: s.skyCatalogPath) {
            return reject("sky catalog not found: \(s.skyCatalogPath)")
        }
        if let e = s.fixedExposure, !(Double(e).map { $0 > 0 && $0.isFinite } ?? false) {
            return reject("fixed exposure must be a positive number")
        }

        let base = (s.outputPath as NSString).deletingPathExtension
        var args: [String] = []
        if s.build { args.append("--build") }
        args += ["--mri-library", s.mriLibraryPath, "--"]
        args += ["--scene", sceneURL.path]
        args += sceneLookArguments(s)
        switch s.format {
        case .png8: break
        case .png16: args += ["--image-bit-depth", "16"]
        case .png16HDR: args += ["--image-bit-depth", "16", "--hdr-output", "pq"]
        case .videoSDR, .videoHDR:
            let n = sceneVideoFrameCount(s)
            let dt = s.diskTimePerSecond / s.videoFPS
            // T1 half a step past the last frame, so rounding never drops it.
            let t1 = s.videoStartTime + (Double(n - 1) + 0.5) * dt
            args += [
                "--trace-hdr-direct", "off",
                "--disk-time", String(format: "%.9g", s.videoStartTime),
                "--disk-time-sweep", String(format: "%.9g:%.9g:%.9g", s.videoStartTime, t1, dt),
                "--disk-time-sweep-dir", base + "_frames",
                "--video-out", base + ".mp4",
                "--video-fps", formatted(s.videoFPS)
            ]
            if s.format == .videoHDR { args += ["--hdr-output", "pq"] }
        }
        args += ["--output", base + ".collisions.bin", "--image-out", s.outputPath]
        var plan = RenderCommandPlan(executablePath: sceneScriptPath, repositoryRoot: ProjectPaths.repositoryRoot,
                                     arguments: args, outputPath: s.outputPath, progressEstimate: estimate)
        plan.sweepFrames = s.format.isVideo ? sceneVideoFrameCount(s) : nil
        return plan
    }

    /// The Look-section overrides a scene render passes on top of the scene.
    static func sceneLookArguments(_ s: SceneRenderInputs) -> [String] {
        var args: [String] = []
        if let look = s.look.flagValue { args += ["--look", look] }
        if let r = s.bloomRadius { args += ["--camera-bloom-radius", formatted(r)] }
        if s.diffractionOff { args += ["--camera-diffraction", "0"] }
        if let e = s.fixedExposure { args += ["--exposure-mode", "fixed", "--exposure", e] }
        if let bg = s.background.flagValue {
            args += ["--background", bg]
            if s.background == .skyAbsolute { args += ["--sky-catalog", s.skyCatalogPath] }
        }
        return args
    }

    // MARK: Scene preview

    /// Output-only flags a scene sets that the warm preview must not inherit:
    /// the preview has its own size, output files and 8-bit display PNG, and
    /// renders one disk time, not a sweep.
    static let sceneServeDroppedFlags: Set<String> = [
        "--width", "--height", "--downsample", "--tile-size", "--linear32-intermediate",
        "--disk-time-sweep", "--disk-time-sweep-dir", "--video-out", "--video-fps",
        "--image-out", "--output", "--image-bit-depth", "--hdr-output", "--trace-hdr-direct",
    ]

    /// Splits the renderer's `--print-scene-args` line (POSIX single quotes).
    static func shellSplit(_ line: String) -> [String] {
        var out: [String] = []
        var cur = ""
        var inQuote = false
        var hasToken = false
        var i = line.startIndex
        while i < line.endIndex {
            let c = line[i]
            if inQuote {
                if c == "'" { inQuote = false } else { cur.append(c) }
            } else if c == "'" {
                inQuote = true; hasToken = true
            } else if c == "\\", line.index(after: i) < line.endIndex {
                i = line.index(after: i); cur.append(line[i]); hasToken = true
            } else if c == " " || c == "\t" {
                if hasToken { out.append(cur); cur = ""; hasToken = false }
            } else {
                cur.append(c); hasToken = true
            }
            i = line.index(after: i)
        }
        if hasToken { out.append(cur) }
        return out
    }

    /// Groups expanded scene flags as (flag, values) in order.
    static func flagGroups(_ tokens: [String]) -> [(flag: String, values: [String])] {
        var groups: [(flag: String, values: [String])] = []
        for t in tokens {
            if t.hasPrefix("--") {
                groups.append((t, []))
            } else if !groups.isEmpty {
                groups[groups.count - 1].values.append(t)
            }
        }
        return groups
    }

    /// Scene flags for the warm preview: the scene's physics, observer and
    /// look, without its output-only flags.
    static func sceneServeFlags(_ tokens: [String]) -> [String] {
        flagGroups(tokens)
            .filter { !sceneServeDroppedFlags.contains($0.flag) }
            .flatMap { [$0.flag] + $0.values }
    }

    /// The scene camera (position, fov, roll in degrees) from expanded flags.
    static func sceneCamera(_ tokens: [String]) -> (x: Double, y: Double, z: Double, fov: Double, roll: Double)? {
        var v: [String: Double] = [:]
        for g in flagGroups(tokens) where g.values.count == 1 {
            if let d = Double(g.values[0]) { v[g.flag] = d }
        }
        guard let x = v["--camX"], let y = v["--camY"], let z = v["--camZ"] else { return nil }
        return (x, y, z, v["--fov"] ?? 58, v["--roll"] ?? 0)
    }
}
