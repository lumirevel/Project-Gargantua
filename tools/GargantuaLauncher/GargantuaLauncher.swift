import SwiftUI

struct GargantuaLauncherView: View {
    @StateObject private var model = LauncherModel()
    @State private var commandExpanded = false

    var body: some View {
        NavigationSplitView {
            sourceSidebar
        } detail: {
            GeometryReader { geo in
                // Explicitly partition the detail width so the three columns
                // always sum to exactly what is on screen — no overflow / clip.
                let total = geo.size.width
                let leftW = min(372, max(264, total * 0.32))
                let rightW = min(320, max(232, total * 0.25))
                let centerW = max(220, total - leftW - rightW - 2)
                VStack(spacing: 0) {
                    WorkflowHeader(model: model)
                        .padding(.horizontal, 16)
                        .padding(.vertical, 8)
                    Divider()
                    HStack(spacing: 0) {
                        ScrollView {
                            VStack(alignment: .leading, spacing: 14) {
                                ScenePanel(model: model)
                                if !model.sceneModeEnabled {
                                    BlackHolePanel(model: model)
                                    SourceSummaryPanel(model: model)
                                    SourceDataPanel(model: model)
                                    ObserverPanel(model: model)
                                    ScienceCertificationPanel(model: model)
                                    if model.observerMode == .eye {
                                        EyeInterpreterPanel(model: model)
                                    }
                                    if model.isCameraMode {
                                        CameraInterpreterPanel(model: model)
                                    }
                                    RenderSetupPanel(model: model)
                                    AdvancedPhysicsPanel(model: model)
                                }
                                PreviewControlsPanel(model: model)
                            }
                            .padding(14)
                            .frame(width: leftW - 28, alignment: .leading)
                        }
                        .frame(width: leftW)

                        Divider()

                        InteractivePreviewPanel(model: model)
                            .frame(width: centerW)

                        Divider()

                        ScrollView {
                            VStack(alignment: .leading, spacing: 14) {
                                CommandPanel(model: model, isExpanded: $commandExpanded)
                                ExecutionPanel(model: model)
                                ResultPanel(model: model)
                            }
                            .padding(14)
                            .frame(width: rightW - 28, alignment: .leading)
                        }
                        .frame(width: rightW)
                    }
                    .frame(maxHeight: .infinity)
                }
                .frame(width: total, height: geo.size.height)
            }
            .navigationTitle("Observation Workflow")
        }
        .navigationSplitViewStyle(.balanced)
        .frame(minWidth: 1060, minHeight: 600)
        .onAppear { model.requestPreviewRender() }
        // Geometry/source/quality changes re-render (and relaunch the warm process
        // when the setup token changes).
        .onChange(of: setupTriggerKey) { model.requestPreviewRender() }
        // Camera/eye interpreter changes (exposure, look, optics, eye) recompose the
        // current view through the warm process — no relaunch, Lightroom-style.
        .onChange(of: model.previewInterpreterToken) { model.requestPreviewReconfig() }
    }

    /// Setup that forces a re-render / relaunch: metric, source, observer, intent,
    /// resolution, disk data, and the preview quality ladder.
    private var setupTriggerKey: String {
        model.previewSetupToken + "|" + String(describing: model.previewQuality)
    }

    private var sourceSidebar: some View {
        List(selection: $model.selectedSourceID) {
            Section("Recommended") {
                sourceRows(statuses: ["recommended", "production-candidate"])
            }
            Section("Diagnostics") {
                sourceRows(statuses: ["diagnostic", "surrogate"])
            }
            Section("Legacy") {
                sourceRows(statuses: ["legacy"])
            }
        }
        .listStyle(.sidebar)
        .navigationTitle("Matter")
        .navigationSplitViewColumnWidth(min: 170, ideal: 200, max: 240)
    }

    @ViewBuilder
    private func sourceRows(statuses: Set<String>) -> some View {
        ForEach(model.sourceModels.filter { statuses.contains($0.status) }) { source in
            VStack(alignment: .leading, spacing: 3) {
                Text(source.title)
                    .font(.headline)
                Text("Catalog \(source.status) · not certified - \(source.layer)")
                    .font(.caption)
                    .foregroundStyle(source.status == "legacy" ? Color.orange : Color.secondary)
            }
            .tag(source.id)
        }
    }
}

private struct WorkflowHeader: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Black Hole -> Matter -> Observer -> Interpreter -> Render")
                .font(.title2.weight(.semibold))
            HStack(spacing: 8) {
                WorkflowStep(title: "Black Hole", detail: model.blackHoleMetric.title, isActive: true)
                WorkflowStep(title: "Matter", detail: model.selectedSource.title, isActive: true)
                WorkflowStep(title: "Observer", detail: model.observerMode.title, isActive: true)
                WorkflowStep(
                    title: "Interpreter",
                    detail: model.isCameraMode
                        ? (model.selectedIntent?.title ?? "Invalid camera output")
                        : "Human vision",
                    isActive: true
                )
                WorkflowStep(
                    title: "Certification",
                    detail: model.selectedScienceCertification.title,
                    isActive: model.scienceCertificationID != "off"
                )
                WorkflowStep(title: "Render", detail: "\(model.outputSize.width)x\(model.outputSize.height)", isActive: model.isRunning)
            }
        }
    }
}

private struct WorkflowStep: View {
    let title: String
    let detail: String
    let isActive: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(title)
                .font(.caption.weight(.semibold))
            Text(detail)
                .font(.caption2)
                .lineLimit(1)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(9)
        .background(isActive ? Color.accentColor.opacity(0.12) : Color.secondary.opacity(0.08), in: RoundedRectangle(cornerRadius: 8))
    }
}

private struct BlackHolePanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("1. Black Hole") {
            VStack(alignment: .leading, spacing: 12) {
                Picker("Metric", selection: $model.blackHoleMetric) {
                    ForEach(BlackHoleMetric.allCases) { metric in
                        Text(metric.title).tag(metric)
                    }
                }
                .pickerStyle(.segmented)

                if model.blackHoleMetric == .kerr {
                    LabeledInputSlider(label: "Spin", value: $model.spin, range: -0.999...0.999, format: "%.3f")
                } else {
                    Text("Schwarzschild fixes spin to zero and removes frame dragging from the generated command.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            .padding(4)
        }
    }
}

private struct SourceSummaryPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("2. Accretion Source") {
            VStack(alignment: .leading, spacing: 6) {
                Text(model.selectedSource.title)
                    .font(.headline)
                Text(model.selectedSource.summary)
                    .foregroundStyle(.secondary)
                HStack {
                    Label(model.selectedSource.layer, systemImage: "scope")
                    Spacer()
                    Text("Catalog \(model.selectedSource.status) · not certification")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(model.selectedSource.status == "legacy" ? Color.orange : Color.secondary)
                }
                .font(.caption)
            }
            .padding(4)
        }
    }
}

private struct SourceDataPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        if model.selectedSourceRequiresDiskHDF5 {
            GroupBox("Source Data") {
                VStack(alignment: .leading, spacing: 6) {
                    HStack(spacing: 10) {
                        TextField(
                            model.selectedSourceID == "mri-shearing-box-disk-v1"
                                ? "MRI shearing-box HDF5/Athena++ snapshot"
                                : "GRMHD HDF5 snapshot",
                            text: $model.diskHDF5Path
                        )
                            .textFieldStyle(.roundedBorder)
                        Button {
                            model.chooseDiskHDF5()
                        } label: {
                            Label("Choose", systemImage: "folder")
                        }
                    }
                    Text(model.sourceDataStatus)
                        .font(.caption)
                        .foregroundStyle(model.sourceDataReady ? Color.green : Color.orange)
                    if model.selectedSourceID == "mri-shearing-box-disk-v1"
                        && (!model.sourceDataReady || !model.hasMRIAtlasStack) {
                        HStack(spacing: 8) {
                            Button(model.sourceDataReady
                                ? "Prepare External Temporal Stack"
                                : "Prepare Athena++ Preview Dataset") {
                                model.prepareMRIPreviewData()
                            }
                            .disabled(model.isPreparingMRIData)
                            if model.isPreparingMRIData {
                                ProgressView().controlSize(.small)
                            }
                            Text(model.sourceDataReady
                                ? "Auto-discovers compatible sibling snapshots and caches a hash-bound stack without modifying the selected HDF5. Only certified radiative-photosphere T_eff frames can animate raw radiance."
                                : "Auto-starts if missing. Bootstrap has no radiative Teff. MRI Play updates measured axisymmetric diagnostic moments, not global morphology; the analytic NT body is unchanged; scientificPromotion=false.")
                                .font(.caption2)
                                .foregroundStyle(Color.secondary)
                        }
                    }
                    if model.hasMRIAtlasStack {
                        Text(model.mriPlaybackModeLabel)
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(model.mriPlaybackRendersTemporalRadiance ? Color.green : Color.orange)
                        Text(model.mriPlaybackRendersTemporalRadiance
                            ? "Certified external HDF5 T_eff drives temporal radiance; no global MRI morphology is inferred or synthesized."
                            : "Play is working when the diagnostic changes while the image stays fixed: axisymmetric-local-moments-v1 contains time-varying one-point statistics, but no spatial phase or radiative T_eff.")
                            .font(.caption2)
                            .foregroundStyle(Color.secondary)
                        HStack(spacing: 8) {
                            Button(model.isMRIAnimating
                                ? "Pause"
                                : (model.mriPlaybackRendersTemporalRadiance ? "Play Radiative T_eff" : "Play Diagnostic Statistics")) {
                                model.toggleMRIAnimation()
                            }
                            .disabled(!model.sourceDataReady || model.isPreparingMRIData)
                            Slider(
                                value: Binding(
                                    get: { model.mriTimePhase },
                                    set: { model.setMRITimePhase($0) }
                                ),
                                in: 0...1
                            )
                            Text(String(format: "phase %.3f", model.mriTimePhase))
                                .font(.caption.monospacedDigit())
                        }
                        HStack(spacing: 8) {
                            ProgressView(value: min(max(model.mriActivityLevel, 0), 1))
                                .frame(maxWidth: 120)
                            Text(String(
                                format: "normalized max(-BₓBᵧ, 0) %.4f · orbit %.3f",
                                model.mriActivityLevel,
                                model.mriOrbit
                            ))
                            .font(.caption.monospacedDigit())
                        }
                    }
                }
                .padding(4)
            }
        }
    }
}

private struct ObserverPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("3. Observer") {
            VStack(alignment: .leading, spacing: 12) {
                Picker("Mode", selection: $model.observerMode) {
                    ForEach(ObserverMode.allCases) { mode in
                        Text(mode.title).tag(mode)
                    }
                }
                .pickerStyle(.segmented)

                if model.isCameraMode {
                    // Menu (not segmented): the intent titles are long and get
                    // clipped as segments in the narrow controls column.
                    Picker("Camera output", selection: $model.renderIntentID) {
                        ForEach(model.renderIntents) { intent in
                            Text(intent.title).tag(intent.id)
                        }
                    }
                    .pickerStyle(.menu)
                    Text(model.selectedIntent?.summary
                        ?? "Unknown camera output intent. Rendering is fail-closed; no camera-rendered fallback is allowed.")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                } else {
                    Text("Human-eye output applies safe-viewing, adaptation, and display interpretation after source radiance is formed.")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                }
            }
            .padding(4)
        }
    }
}

private struct ScienceCertificationPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("Science Certification (independent)") {
            VStack(alignment: .leading, spacing: 8) {
                Picker("Evidence request", selection: $model.scienceCertificationID) {
                    ForEach(model.scienceCertifications) { certification in
                        Text(certification.title).tag(certification.id)
                    }
                }
                .pickerStyle(.menu)

                let certification = model.selectedScienceCertification
                HStack(spacing: 6) {
                    Text("Scientific-promotion ledger:")
                    Text(certification.ledgerStatus)
                        .fontWeight(.semibold)
                        .foregroundStyle(
                            certification.admissionStatus == "blocked"
                                ? Color.red
                                : Color.secondary
                        )
                }
                .font(.caption)

                Text(certification.summary)
                    .font(.caption)
                    .foregroundStyle(.secondary)
                if let blocker = certification.blocker {
                    Text(blocker)
                        .font(.caption)
                        .foregroundStyle(.orange)
                }
                Text("Source catalog labels such as recommended or production-candidate never confer scientific certification. Camera output is a separate presentation choice.")
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .padding(4)
        }
    }
}

private struct EyeInterpreterPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("4. Human Eye Interpreter") {
            VStack(alignment: .leading, spacing: 12) {
                Picker("Photometric model", selection: $model.eyePhotometric) {
                    ForEach(EyePhotometricMode.allCases) { mode in
                        Text(mode.rawValue).tag(mode)
                    }
                }
                .pickerStyle(.segmented)

                Toggle("Use neutral-density safe-viewing filter", isOn: $model.useEyeND)
                if model.useEyeND {
                    LabeledInputSlider(label: "ND density", value: $model.eyeND, range: 0...8, format: "%.1f")
                }

                Toggle("Override adaptation luminance", isOn: $model.useEyeAdaptation)
                if model.useEyeAdaptation {
                    HStack {
                        Text("Adaptation")
                        Slider(value: $model.eyeAdaptation, in: 0.1...12000)
                        Text("\(Int(model.eyeAdaptation)) cd/m2")
                            .monospacedDigit()
                            .frame(width: 92, alignment: .trailing)
                    }
                }
            }
            .padding(4)
        }
    }
}

private struct CameraInterpreterPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("4. Camera Interpreter") {
            VStack(alignment: .leading, spacing: 14) {
                if model.isRawLikeCamera {
                    Label("RAW audit disables camera look, flare, DOF, PSF, and display noise. It writes linear32 and RGGB sidecars.", systemImage: "checkmark.seal")
                        .font(.callout)
                        .foregroundStyle(.secondary)
                } else {
                    cameraExposure
                    Divider()
                    cameraOptics
                    Divider()
                    cinematicControls
                }
            }
            .padding(4)
        }
    }

    private var cameraExposure: some View {
        VStack(alignment: .leading, spacing: 10) {
            // Menu (not segmented): five long titles get clipped as segments in the
            // narrow controls column.
            Picker("Exposure mode", selection: $model.exposureProgram) {
                ForEach(CameraExposureProgram.allCases) { program in
                    Text(program.title).tag(program)
                }
            }
            .pickerStyle(.menu)
            Text(model.exposureProgram.summary)
                .font(.caption)
                .foregroundStyle(.secondary)

            Picker("Control precision", selection: $model.exposureGranularity) {
                ForEach(ExposureControlGranularity.allCases) { mode in
                    Text(mode.title).tag(mode)
                }
            }
            .pickerStyle(.segmented)

            if model.exposureProgram != .fixedEV && model.exposureProgram != .shutterPriority {
                ApertureControl(model: model)
            }
            if model.exposureProgram == .manual || model.exposureProgram == .shutterPriority {
                ShutterControl(model: model)
            }
            if model.exposureProgram != .fixedEV {
                ISOControl(model: model)
            }
            if model.exposureProgram == .aperturePriority || model.exposureProgram == .shutterPriority || model.exposureProgram == .fixedEV {
                LabeledInputSlider(label: "EV", value: $model.exposureEV, range: -8...8, format: "%.1f")
            }
        }
    }

    private var cameraOptics: some View {
        VStack(alignment: .leading, spacing: 10) {
            LabeledInputSlider(label: "Diffraction", value: $model.diffractionStrength, range: 0...0.25, format: "%.3f")
            LabeledInputSlider(label: "PSF blur", value: $model.psfSigma, range: 0...3, format: "%.2f")

            Picker("Photon noise", selection: $model.cameraPhotonNoise) {
                ForEach(CameraPhotonNoiseMode.allCases) { mode in
                    Text(mode.rawValue).tag(mode)
                }
            }
            .pickerStyle(.segmented)
            LabeledInputSlider(label: "Photon scale", value: $model.cameraPhotonScale, range: 0.1...5.0, format: "%.2f")

            DisclosureGroup("Expert display-domain noise") {
                LabeledInputSlider(label: "Read noise", value: $model.readNoise, range: 0...0.1, format: "%.3f")
                LabeledInputSlider(label: "Shot noise", value: $model.shotNoise, range: 0...0.1, format: "%.3f")
            }
        }
    }

    private var cinematicControls: some View {
        VStack(alignment: .leading, spacing: 10) {
            Toggle("Color grading / tone curve", isOn: $model.enableColorGrade)
            Toggle("Show experimental cinematic controls", isOn: $model.allowExperimentalCinematicControls)
            if model.allowExperimentalCinematicControls {
                Toggle("Cinematic flare / glare", isOn: $model.enableCinematicEffects)
                LabeledInputSlider(label: "Flare", value: $model.flareStrength, range: 0...1, format: "%.2f")
                    .disabled(!model.enableCinematicEffects)

                Toggle("Depth of field", isOn: $model.enableDepthOfField)
                if model.enableDepthOfField {
                    LabeledInputSlider(label: "Focus depth", value: $model.focusDepth, range: 1...80, format: "%.1f")
                }

                LabeledInputSlider(label: "Motion samples", value: $model.motionBlurSamples, range: 1...64, format: "%.0f")
                if model.motionBlurSamples > 1.5 {
                    LabeledInputSlider(label: "Time lapse", value: $model.motionBlurTimeLapse, range: 0.05...20, format: "%.2f")
                }
            }
        }
    }
}

private struct ApertureControl: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        if model.exposureGranularity == .stops {
            StopSlider(
                label: "Aperture",
                valueText: "f/\(String(format: "%.1f", model.fNumber))",
                index: Binding(
                    get: { CameraStopTables.nearestIndex(model.fNumber, in: CameraStopTables.fNumbers) },
                    set: { model.setFNumberStop(index: $0) }
                ),
                maxIndex: Double(CameraStopTables.fNumbers.count - 1)
            )
        } else {
            LabeledInputSlider(label: "f-number", value: $model.fNumber, range: 0.7...22, format: "%.2f")
        }
    }
}

private struct ISOControl: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        if model.exposureGranularity == .stops {
            StopSlider(
                label: "ISO",
                valueText: String(format: "%.0f", model.iso),
                index: Binding(
                    get: { CameraStopTables.nearestIndex(model.iso, in: CameraStopTables.isoValues) },
                    set: { model.setISOStop(index: $0) }
                ),
                maxIndex: Double(CameraStopTables.isoValues.count - 1)
            )
        } else {
            HStack(spacing: 8) {
                Text("ISO").frame(width: 80, alignment: .leading)
                Slider(value: $model.iso, in: 50...12800, step: 1)
                TextField("ISO", value: $model.iso, format: .number.precision(.fractionLength(0)))
                    .textFieldStyle(.roundedBorder)
                    .multilineTextAlignment(.trailing)
                    .frame(width: 56)
            }
        }
    }
}

private struct ShutterControl: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        if model.exposureGranularity == .stops {
            StopSlider(
                label: "Shutter",
                valueText: model.shutter,
                index: Binding(
                    get: { CameraStopTables.shutterIndex(model.shutter) },
                    set: { model.setShutterStop(index: $0) }
                ),
                maxIndex: Double(CameraStopTables.shutters.count - 1)
            )
        } else {
            HStack(spacing: 8) {
                Text("Shutter").frame(width: 80, alignment: .leading)
                TextField("1/60 or seconds", text: $model.shutter)
                    .textFieldStyle(.roundedBorder)
            }
        }
    }
}

private struct StopSlider: View {
    let label: String
    let valueText: String
    @Binding var index: Double
    let maxIndex: Double

    var body: some View {
        HStack(spacing: 8) {
            Text(label).frame(width: 80, alignment: .leading)
            Slider(value: $index, in: 0...maxIndex, step: 1)
            Text(valueText)
                .monospacedDigit()
                .lineLimit(1)
                .frame(width: 56, alignment: .trailing)
        }
    }
}

/// Render a scene file (scenes/*.json) with a chosen output format, video
/// length, and look / optics / exposure / sky overrides. The overrides are
/// interpreter flags passed after the scene; the scene's physics is untouched.
private struct ScenePanel: View {
    @ObservedObject var model: LauncherModel
    @State private var advancedExpanded = false

    var body: some View {
        GroupBox {
            VStack(alignment: .leading, spacing: 14) {
                HStack {
                    Text("Scene").font(.headline)
                    Spacer()
                    Toggle("", isOn: $model.sceneModeEnabled)
                        .toggleStyle(.switch)
                        .controlSize(.small)
                        .labelsHidden()
                        .help("Render a scene file instead of the panels below")
                }
                if model.sceneModeEnabled {
                    Picker("", selection: $model.sceneFile) {
                        ForEach(model.sceneFiles, id: \.self) { file in
                            Text(Self.sceneTitle(file)).tag(file)
                        }
                    }
                    .labelsHidden()
                    .help("Physics, camera and framing come from the scene file")

                    section("Output") {
                        row("Format") {
                            Picker("", selection: $model.sceneOutputFormat) {
                                ForEach(SceneOutputFormat.allCases) { f in Text(f.rawValue).tag(f) }
                            }
                            .labelsHidden()
                        }
                        if model.sceneOutputFormat.isVideo {
                            row("Length") {
                                HStack(spacing: 6) {
                                    TextField("", value: $model.sceneVideoSeconds, format: .number)
                                        .textFieldStyle(.roundedBorder)
                                        .multilineTextAlignment(.trailing)
                                        .frame(width: 60)
                                    Text("seconds").foregroundStyle(.secondary)
                                }
                            }
                            row("Frame rate") {
                                Picker("", selection: $model.sceneVideoFPS) {
                                    Text("24").tag(24.0)
                                    Text("30").tag(30.0)
                                    Text("60").tag(60.0)
                                }
                                .pickerStyle(.segmented)
                                .labelsHidden()
                                .fixedSize()
                            }
                            row("Speed") {
                                Picker("", selection: $model.sceneSpeed) {
                                    ForEach([0.25, 0.5, 1.0, 2.0, 4.0, 8.0], id: \.self) { v in
                                        Text(v == 1 ? "Real time" : String(format: "%g× real time", v)).tag(v)
                                    }
                                }
                                .labelsHidden()
                                .help("Disk rotation speed relative to W13 real time (0.0475758 disk time per 30 fps frame)")
                            }
                            row("Start") {
                                HStack(spacing: 6) {
                                    TextField("", value: $model.sceneVideoStartTime, format: .number)
                                        .textFieldStyle(.roundedBorder)
                                        .frame(width: 90)
                                    Text("disk time").foregroundStyle(.secondary)
                                }
                            }
                        }
                        row("File") {
                            TextField("output.png", text: $model.outputPath)
                                .textFieldStyle(.roundedBorder)
                                .help("A video is written next to this PNG as .mp4; the PNG shows the first frame")
                        }
                        Text(summary)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }

                    section("Look") {
                        row("Look") {
                            Picker("", selection: $model.sceneLook) {
                                ForEach(SceneLookOverride.allCases) { l in Text(l.rawValue).tag(l) }
                            }
                            .labelsHidden()
                        }
                        row("Bloom") {
                            HStack(spacing: 6) {
                                Toggle("", isOn: $model.sceneBloomOverride)
                                    .labelsHidden()
                                    .help("Override the scene's bloom radius")
                                if model.sceneBloomOverride {
                                    Slider(value: $model.sceneBloomRadius, in: 1...256)
                                    Text(String(format: "%.0f px", model.sceneBloomRadius))
                                        .monospacedDigit()
                                        .foregroundStyle(.secondary)
                                        .frame(width: 48, alignment: .trailing)
                                } else {
                                    Text("Scene").foregroundStyle(.secondary)
                                }
                            }
                        }
                        row("Diffraction") {
                            Toggle("Off", isOn: $model.sceneDiffractionOff)
                        }
                        row("Exposure") {
                            VStack(alignment: .leading, spacing: 6) {
                                Picker("", selection: $model.sceneExposureFixed) {
                                    Text("Scene").tag(false)
                                    Text("Fixed").tag(true)
                                }
                                .pickerStyle(.segmented)
                                .labelsHidden()
                                .fixedSize()
                                if model.sceneExposureFixed {
                                    TextField("", text: $model.sceneExposureValue)
                                        .textFieldStyle(.roundedBorder)
                                        .help("Scene-linear multiplier (--exposure). 5.383e-09 is the W13 hero video value; a fixed value keeps a video from flickering.")
                                }
                            }
                        }
                        row("Sky") {
                            Picker("", selection: $model.sceneBackground) {
                                ForEach(SceneBackgroundOverride.allCases) { b in Text(b.rawValue).tag(b) }
                            }
                            .labelsHidden()
                        }
                    }

                    DisclosureGroup("Advanced", isExpanded: $advancedExpanded) {
                        VStack(alignment: .leading, spacing: 8) {
                            pathField("MRI library", text: $model.sceneMRILibraryPath)
                            pathField("Sky catalog", text: $model.sceneSkyCatalogPath)
                            Toggle("Skip build", isOn: $model.noBuild)
                        }
                        .padding(.top, 6)
                    }
                    .font(.callout)

                    if let reason = model.scenePlan.admissionError {
                        Label(reason, systemImage: "exclamationmark.triangle.fill")
                            .font(.caption)
                            .foregroundStyle(.orange)
                    } else if model.sceneVideoPath != nil {
                        Button {
                            model.revealSceneVideo()
                        } label: {
                            Label("Show video in Finder", systemImage: "folder")
                        }
                        .controlSize(.small)
                        .disabled(model.isRunning)
                    }
                }
            }
            .padding(6)
        }
    }

    private var summary: String {
        let name = ((model.outputPath as NSString).deletingPathExtension as NSString).lastPathComponent
        if model.sceneOutputFormat.isVideo {
            let n = RenderCommandPlanner.sceneVideoFrameCount(model.sceneInputs(build: false))
            let kind = model.sceneOutputFormat == .videoHDR ? "HDR10 (PQ, 1000 nits)" : "SDR 10-bit"
            return "\(n) frames · \(kind) → \(name).mp4"
        }
        switch model.sceneOutputFormat {
        case .png16HDR: return "HDR10 PNG (PQ, 1000 nits) → \(name).png"
        case .png16: return "16-bit PNG → \(name).png"
        default: return "8-bit PNG → \(name).png"
        }
    }

    private static func sceneTitle(_ file: String) -> String {
        let base = ((file as NSString).lastPathComponent as NSString).deletingPathExtension
        return base.replacingOccurrences(of: "_", with: " ")
            .replacingOccurrences(of: "w13 hero", with: "W13 hero")
            .replacingOccurrences(of: "1080p", with: "· 1080p")
            .replacingOccurrences(of: "video 4k", with: "· 4K video")
            .replacingOccurrences(of: " 4k", with: " · 4K")
    }

    @ViewBuilder
    private func section<Content: View>(_ title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            Text(title.uppercased())
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            content()
        }
    }

    private func row<Content: View>(_ label: String, @ViewBuilder content: () -> Content) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(label)
                .foregroundStyle(.secondary)
                .frame(width: 72, alignment: .leading)
            content()
                .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private func pathField(_ label: String, text: Binding<String>) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(label).font(.caption).foregroundStyle(.secondary)
            TextField(label, text: text)
                .textFieldStyle(.roundedBorder)
                .font(.system(.caption, design: .monospaced))
                .truncationMode(.head)
        }
    }
}

private struct RenderSetupPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("5. Final Render Setup") {
            VStack(alignment: .leading, spacing: 12) {
                Picker("Quality", selection: $model.quality) {
                    ForEach(RenderQuality.allCases) { quality in
                        Text(quality.rawValue).tag(quality)
                    }
                }
                .pickerStyle(.segmented)

                Picker("Size", selection: $model.aspect) {
                    ForEach(OutputAspect.allCases) { aspect in
                        Text(aspect.title).tag(aspect)
                    }
                }
                .pickerStyle(.menu)

                if model.aspect == .custom {
                    Grid(alignment: .leading, horizontalSpacing: 10, verticalSpacing: 8) {
                        GridRow {
                            Text("Width")
                            TextField("Width", value: $model.customWidth, format: .number)
                                .textFieldStyle(.roundedBorder)
                                .frame(width: 84)
                            Stepper("", value: $model.customWidth, in: 64...8192, step: 64)
                                .labelsHidden()
                        }
                        GridRow {
                            Text("Height")
                            TextField("Height", value: $model.customHeight, format: .number)
                                .textFieldStyle(.roundedBorder)
                                .frame(width: 84)
                            Stepper("", value: $model.customHeight, in: 64...8192, step: 64)
                                .labelsHidden()
                        }
                    }
                }

                Picker("SSAA", selection: $model.ssaa) {
                    ForEach(RenderSampling.allCases) { sampling in
                        Text(sampling.title).tag(sampling)
                    }
                }
                .pickerStyle(.segmented)

                VStack(alignment: .leading, spacing: 4) {
                    Picker("Temporal AA (sub-pixel jitter)", selection: $model.taaSamples) {
                        Text("Off").tag(1)
                        Text("4×").tag(4)
                        Text("8×").tag(8)
                        Text("16×").tag(16)
                    }
                    .pickerStyle(.segmented)
                    Text("Final render only — averages N Halton-jittered passes in linear HDR for smoother edges. Camera-sampling only; physics unchanged. Ignored for the raw-like intent and the live preview.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Toggle("Skip build", isOn: $model.noBuild)
                TextField("Output path", text: $model.outputPath)
                    .textFieldStyle(.roundedBorder)
            }
            .padding(4)
        }
    }
}

private struct AdvancedPhysicsPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("Advanced Geometry And Validation") {
            DisclosureGroup("Physics / ray validation controls", isExpanded: $model.showAdvancedPhysics) {
                VStack(alignment: .leading, spacing: 12) {
                    Picker("Ray bundle", selection: $model.rayBundleMode) {
                        ForEach(RayBundleMode.allCases) { mode in
                            Text(mode.title).tag(mode)
                        }
                    }
                    .pickerStyle(.segmented)
                    if model.rayBundleMode == .jacobian {
                        LabeledInputSlider(label: "Jacobian strength", value: $model.rayBundleJacobianStrength, range: 0...4, format: "%.2f")
                        LabeledInputSlider(label: "Footprint clamp", value: $model.rayBundleFootprintClamp, range: 0...20, format: "%.1f")
                    }
                    Text("Ray-bundle controls affect physical sampling cost and are kept out of the preset path until explicitly opened.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                .padding(.top, 8)
            }
        }
    }
}

private struct CommandPanel: View {
    @ObservedObject var model: LauncherModel
    @Binding var isExpanded: Bool

    var body: some View {
        GroupBox("Generated CLI") {
            DisclosureGroup("Show command", isExpanded: $isExpanded) {
                Text(model.commandPreview)
                    .font(.system(.caption, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(10)
                    .background(.quaternary.opacity(0.35), in: RoundedRectangle(cornerRadius: 6))
            }
            .padding(4)
        }
    }
}

private struct ExecutionPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("Run") {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 8) {
                    ProgressView(value: model.progressFraction)
                        .frame(maxWidth: .infinity)
                    Text(model.progressLabel)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineLimit(1)
                        .frame(width: 104, alignment: .trailing)
                }
                HStack(spacing: 8) {
                    Button {
                        model.runRender()
                    } label: {
                        Label(model.isRunning ? "Rendering" : "Render", systemImage: "play.fill")
                    }
                    .keyboardShortcut(.return, modifiers: .command)
                    .disabled(model.isRunning || !model.renderAdmissionReady)
                    Button {
                        model.stopRender()
                    } label: {
                        Image(systemName: "stop.fill")
                    }
                    .help("Stop render")
                    .disabled(!model.isRunning)
                    Button {
                        model.copyCommandToPasteboard()
                    } label: {
                        Image(systemName: "doc.on.doc")
                    }
                    .help("Copy generated command")
                    Button {
                        model.refreshResult()
                    } label: {
                        Image(systemName: "arrow.clockwise")
                    }
                    .help("Reload final result")
                    Spacer(minLength: 0)
                }
                if !model.progressWorkLabel.isEmpty {
                    Text(model.progressWorkLabel)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                ScrollView {
                    Text(model.logText)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(8)
                }
                .frame(minHeight: 130)
                .background(.quaternary.opacity(0.22), in: RoundedRectangle(cornerRadius: 6))
            }
            .padding(4)
        }
    }
}

private struct InteractivePreviewPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        ZStack(alignment: .topLeading) {
            Color.black
            InteractivePreviewViewport(model: model)

            if model.previewImage == nil {
                VStack(spacing: 8) {
                    Image(systemName: "photo")
                        .font(.largeTitle)
                    Text(model.previewStatus)
                        .font(.caption)
                        .multilineTextAlignment(.center)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            }

            previewHUD
                .padding(12)

            VStack {
                Spacer()
                Text(model.isPreviewInteracting ? "Release to render this static view" : "Drag to change the static viewpoint · Scroll or pinch to zoom")
                    .font(.caption2)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(.black.opacity(0.42), in: Capsule())
                    .foregroundStyle(.white.opacity(0.85))
                    .padding(.bottom, 14)
            }
            .frame(maxWidth: .infinity)
        }
    }

    private var previewHUD: some View {
        HStack(spacing: 8) {
            if model.isPreviewRendering {
                ProgressView().controlSize(.small).tint(.white)
            } else {
                Image(systemName: "viewfinder").font(.caption)
            }
            Text(model.previewStatus)
                .font(.caption.weight(.medium))
        }
        .monospacedDigit()
        .foregroundStyle(.white.opacity(0.92))
        .padding(.horizontal, 10)
        .padding(.vertical, 6)
        .background(.black.opacity(0.42), in: Capsule())
    }
}

private struct PreviewControlsPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        GroupBox("Interactive Preview") {
            VStack(alignment: .leading, spacing: 12) {
                Picker("Quality", selection: $model.previewQuality) {
                    ForEach(PreviewQuality.allCases) { quality in
                        Text(quality.title).tag(quality)
                    }
                }
                .pickerStyle(.segmented)

                HStack {
                    Toggle("Auto", isOn: $model.autoPreview)
                        .toggleStyle(.checkbox)
                    Spacer()
                    Button {
                        model.renderPreviewNow()
                    } label: {
                        Label("Render preview", systemImage: "bolt.fill")
                    }
                    .controlSize(.small)
                    .disabled(model.isPreviewRendering || !model.sourceDataReady)
                }

                Divider()
                cameraControls

                Text("The preview runs the SAME renderer as Final Render — identical physics, disk model and colour science — only at lower resolution. Viewpoint changes are independent static observer poses, not a moving-observer worldline; each change renders a quick pass, then a sharper one.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            .padding(4)
        }
    }

    private var cameraControls: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("Static viewpoint scrub")
                    .font(.caption.weight(.semibold))
                Spacer()
                Button {
                    model.resetPreviewCamera()
                } label: {
                    Label("Reset", systemImage: "arrow.counterclockwise")
                }
                .controlSize(.small)
            }
            PreviewSlider(
                label: "Distance",
                value: Binding(
                    get: { Double(model.camera.state.radius) },
                    set: { model.setPreviewRadius($0) }
                ),
                range: Double(model.camera.minRadius)...Double(model.camera.maxRadius),
                format: "%.1f"
            )
            PreviewSlider(
                label: "Azimuth",
                value: Binding(
                    get: {
                        let d = model.camera.state.azimuthDegrees
                        return d - 360.0 * (d / 360.0).rounded()
                    },
                    set: { model.setPreviewAzimuth($0) }
                ),
                range: -180...180,
                format: "%.0f"
            )
            PreviewSlider(
                label: "Elevation",
                value: Binding(
                    get: { model.camera.state.elevationDegrees },
                    set: { model.setPreviewElevation($0) }
                ),
                range: -86...86,
                format: "%.0f"
            )
            PreviewSlider(
                label: "FOV",
                value: Binding(
                    get: { Double(model.camera.state.fov) },
                    set: { model.setPreviewFov($0) }
                ),
                range: 14...110,
                format: "%.0f"
            )
        }
    }
}

private struct PreviewSlider: View {
    let label: String
    @Binding var value: Double
    let range: ClosedRange<Double>
    let format: String

    var body: some View {
        HStack {
            Text(label)
                .frame(width: 72, alignment: .leading)
            Slider(value: $value, in: range)
            Text(String(format: format, value))
                .monospacedDigit()
                .frame(width: 52, alignment: .trailing)
        }
    }
}

private struct ResultPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack {
                Text("Final Result")
                    .font(.headline)
                Spacer()
                Button {
                    model.revealOutput()
                } label: {
                    Image(systemName: "arrow.up.right.square")
                }
                .help("Reveal final output in Finder")
            }
            ZStack {
                RoundedRectangle(cornerRadius: 8)
                    .fill(.black)
                if let image = model.resultImage {
                    Image(nsImage: image)
                        .resizable()
                        .scaledToFit()
                        .padding(10)
                } else {
                    VStack(spacing: 8) {
                        Image(systemName: "photo.on.rectangle")
                            .font(.largeTitle)
                        Text(model.resultStatus)
                            .font(.caption)
                    }
                    .foregroundStyle(.secondary)
                }
            }
            .frame(maxWidth: .infinity, minHeight: 210)

            Text(model.resultStatus)
                .font(.caption)
                .foregroundStyle(.secondary)
            Text(model.outputPath)
                .font(.system(.caption2, design: .monospaced))
                .textSelection(.enabled)
                .foregroundStyle(.tertiary)
        }
    }
}

private struct LabeledInputSlider: View {
    let label: String
    @Binding var value: Double
    let range: ClosedRange<Double>
    var format: String = "%.2f"

    var body: some View {
        HStack(spacing: 8) {
            Text(label)
                .lineLimit(1)
                .frame(width: 80, alignment: .leading)
            Slider(value: $value, in: range)
            TextField(label, value: $value, format: .number)
                .textFieldStyle(.roundedBorder)
                .multilineTextAlignment(.trailing)
                .frame(width: 56)
        }
    }
}

@main
struct GargantuaLauncherApp: App {
    var body: some Scene {
        WindowGroup("Project-Gargantua Launcher") {
            GargantuaLauncherView()
        }
        .defaultSize(width: 1180, height: 720)
        .commands {
            CommandGroup(replacing: .newItem) {}
        }
    }
}
