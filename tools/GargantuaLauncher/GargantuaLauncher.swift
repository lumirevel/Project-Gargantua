import SwiftUI

struct GargantuaLauncherView: View {
    @StateObject private var model = LauncherModel()
    @State private var commandExpanded = false

    var body: some View {
        GeometryReader { geo in
                // Explicitly partition the detail width so the three columns
                // always sum to exactly what is on screen — no overflow / clip.
                let total = geo.size.width
                let leftW = min(400, max(300, total * 0.30))
                let rightW = min(340, max(250, total * 0.24))
                let centerW = max(220, total - leftW - rightW - 2)
                VStack(spacing: 0) {
                    WorkflowHeader(model: model)
                        .padding(.horizontal, 14)
                        .padding(.vertical, 10)
                    Divider()
                    HStack(spacing: 0) {
                        ScrollView {
                            ControlColumn(model: model)
                            .padding(14)
                            .frame(width: leftW - 28, alignment: .leading)
                        }
                        .frame(width: leftW)

                        Divider()

                        InteractivePreviewPanel(model: model)
                            .frame(width: centerW)

                        Divider()

                        ScrollView {
                            RunColumn(model: model, commandExpanded: $commandExpanded)
                            .padding(14)
                            .frame(width: rightW - 28, alignment: .leading)
                        }
                        .frame(width: rightW)
                    }
                    .frame(maxHeight: .infinity)
                }
                .frame(width: total, height: geo.size.height)
        }
        .frame(minWidth: 980, minHeight: 600)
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
}

// MARK: - Shared panel style

/// A titled card: small caps title (with an optional info tooltip and a
/// trailing accessory) above a softly filled rounded box.
struct Panel<Content: View, Accessory: View>: View {
    let title: String
    var info: String? = nil
    @ViewBuilder var accessory: () -> Accessory
    @ViewBuilder var content: () -> Content

    init(_ title: String, info: String? = nil,
         @ViewBuilder accessory: @escaping () -> Accessory,
         @ViewBuilder content: @escaping () -> Content) {
        self.title = title
        self.info = info
        self.accessory = accessory
        self.content = content
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 5) {
                Text(title.uppercased())
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                if let info {
                    Image(systemName: "info.circle")
                        .font(.caption)
                        .foregroundStyle(.tertiary)
                        .help(info)
                }
                Spacer(minLength: 4)
                accessory()
            }
            .padding(.horizontal, 4)
            VStack(alignment: .leading, spacing: 10) {
                content()
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 10).fill(Color.primary.opacity(0.05)))
        }
    }
}

extension Panel where Accessory == EmptyView {
    init(_ title: String, info: String? = nil, @ViewBuilder content: @escaping () -> Content) {
        self.init(title, info: info, accessory: { EmptyView() }, content: content)
    }
}

/// One form line: a fixed-width secondary label, then the control.
struct FormRow<Content: View>: View {
    let label: String
    @ViewBuilder var content: () -> Content

    init(_ label: String, @ViewBuilder content: @escaping () -> Content) {
        self.label = label
        self.content = content
    }

    var body: some View {
        HStack(alignment: .center, spacing: 10) {
            Text(label)
                .foregroundStyle(.secondary)
                .lineLimit(1)
                .frame(width: FormRow.labelWidth, alignment: .leading)
            content()
                .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    static var labelWidth: CGFloat { 84 }
}

/// Small sub-heading inside a panel.
struct SubHeading: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View {
        Text(text)
            .font(.caption.weight(.semibold))
            .foregroundStyle(.secondary)
            .padding(.top, 2)
    }
}

/// Secondary explanatory line.
struct Note: View {
    let text: String
    var color: Color = .secondary
    init(_ text: String, color: Color = .secondary) {
        self.text = text
        self.color = color
    }
    var body: some View {
        Text(text)
            .font(.caption)
            .foregroundStyle(color)
            .fixedSize(horizontal: false, vertical: true)
    }
}

// MARK: - Header

private struct WorkflowHeader: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        HStack(spacing: 8) {
            if model.sceneModeEnabled {
                WorkflowStep(title: "Scene", detail: ((model.sceneFile as NSString).lastPathComponent as NSString).deletingPathExtension, isActive: true)
                WorkflowStep(title: "Output", detail: model.sceneOutputFormat.rawValue, isActive: true)
                WorkflowStep(title: "Look", detail: model.sceneLook.rawValue, isActive: true)
                WorkflowStep(title: "Render", detail: model.isRunning ? "Rendering…" : "Ready", isActive: model.isRunning)
            } else {
                WorkflowStep(title: "Black Hole", detail: model.blackHoleMetric.title, isActive: true)
                chevron
                WorkflowStep(title: "Matter", detail: model.selectedSource.title, isActive: true)
                chevron
                WorkflowStep(title: "Observer", detail: model.observerMode.title, isActive: true)
                chevron
                WorkflowStep(
                    title: "Interpreter",
                    detail: model.isCameraMode
                        ? (model.selectedIntent?.title ?? "Invalid camera output")
                        : "Human vision",
                    isActive: true
                )
                chevron
                WorkflowStep(
                    title: "Certification",
                    detail: model.selectedScienceCertification.title,
                    isActive: model.scienceCertificationID != "off"
                )
                chevron
                WorkflowStep(title: "Render", detail: "\(model.outputSize.width)×\(model.outputSize.height)", isActive: model.isRunning)
            }
        }
    }

    private var chevron: some View {
        Image(systemName: "chevron.right")
            .font(.caption2.weight(.semibold))
            .foregroundStyle(.tertiary)
    }
}

private struct WorkflowStep: View {
    let title: String
    let detail: String
    let isActive: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title.uppercased())
                .font(.caption2.weight(.semibold))
                .foregroundStyle(.secondary)
            Text(detail)
                .font(.callout)
                .lineLimit(1)
                .truncationMode(.tail)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 10)
        .padding(.vertical, 7)
        .background(
            RoundedRectangle(cornerRadius: 8)
                .fill(isActive ? Color.accentColor.opacity(0.16) : Color.primary.opacity(0.05))
        )
    }
}

// MARK: - Physics / observer panels

private struct BlackHolePanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Black hole") {
            FormRow("Metric") {
                Picker("", selection: $model.blackHoleMetric) {
                    ForEach(BlackHoleMetric.allCases) { metric in
                        Text(metric.title).tag(metric)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            if model.blackHoleMetric == .kerr {
                LabeledInputSlider(label: "Spin", value: $model.spin, range: -0.999...0.999, format: "%.3f")
            } else {
                Note("Schwarzschild fixes spin to zero and removes frame dragging from the generated command.")
            }
        }
    }
}

private struct SourceSummaryPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Matter") {
            FormRow("Model") {
                Picker("", selection: $model.selectedSourceID) {
                    Section("Recommended") {
                        sourceItems(statuses: ["recommended", "production-candidate"])
                    }
                    Section("Diagnostics") {
                        sourceItems(statuses: ["diagnostic", "surrogate"])
                    }
                    Section("Legacy") {
                        sourceItems(statuses: ["legacy"])
                    }
                }
                .pickerStyle(.menu)
                .labelsHidden()
            }
            Note(model.selectedSource.summary)
            HStack(spacing: 6) {
                Label(model.selectedSource.layer, systemImage: "scope")
                    .lineLimit(1)
                Spacer(minLength: 4)
                Text("Catalog \(model.selectedSource.status) · not certification")
                    .lineLimit(1)
                    .foregroundStyle(model.selectedSource.status == "legacy" ? Color.orange : Color.secondary)
            }
            .font(.caption)
            .foregroundStyle(.secondary)
        }
    }

    @ViewBuilder
    private func sourceItems(statuses: Set<String>) -> some View {
        ForEach(model.sourceModels.filter { statuses.contains($0.status) }) { source in
            Text(source.title).tag(source.id)
        }
    }
}

private struct SourceDataPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        if model.selectedSourceRequiresDiskHDF5 {
            Panel("Source data") {
                HStack(spacing: 8) {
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
                        Image(systemName: "folder")
                    }
                    .help("Choose a snapshot")
                }
                if model.isPreparingMRIData {
                    HStack(alignment: .top, spacing: 8) {
                        ProgressView().controlSize(.small)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(model.sourceDataReady
                                ? "Checking the snapshot and building the time stack…"
                                : "Preparing MRI preview data…")
                                .font(.caption.weight(.semibold))
                            Text(model.sourceDataReady
                                ? "The selected HDF5 is read only; this usually takes a few seconds."
                                : "Running a small Athena++ shearing-box simulation, about 2 minutes. The first run may also download and build Athena++.")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                                .fixedSize(horizontal: false, vertical: true)
                        }
                    }
                } else {
                    Label(model.sourceDataStatus,
                          systemImage: model.sourceDataReady ? "checkmark.circle.fill" : "exclamationmark.triangle.fill")
                        .font(.caption)
                        .foregroundStyle(model.sourceDataReady ? Color.green : Color.orange)
                }
                if model.selectedSourceID == "mri-shearing-box-disk-v1"
                    && !model.isPreparingMRIData
                    && (!model.sourceDataReady || !model.hasMRIAtlasStack) {
                    HStack(spacing: 8) {
                        Button(model.sourceDataReady
                            ? "Prepare External Temporal Stack"
                            : "Prepare Athena++ Preview Dataset") {
                            model.prepareMRIPreviewData()
                        }
                        .controlSize(.small)
                        .disabled(model.isPreparingMRIData)
                        .help(model.sourceDataReady
                            ? "Auto-discovers compatible sibling snapshots and caches a hash-bound stack without modifying the selected HDF5. Only certified radiative-photosphere T_eff frames can animate raw radiance."
                            : "Auto-starts if missing. Bootstrap has no radiative Teff. MRI Play updates measured axisymmetric diagnostic moments, not global morphology; the analytic NT body is unchanged; scientificPromotion=false.")
                    }
                }
                if model.hasMRIAtlasStack {
                    SubHeading("MRI playback")
                    Text(model.mriPlaybackModeLabel)
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(model.mriPlaybackRendersTemporalRadiance ? Color.green : Color.orange)
                    Note(model.mriPlaybackRendersTemporalRadiance
                        ? "Certified external HDF5 T_eff drives temporal radiance; no global MRI morphology is inferred or synthesized."
                        : "Play is working when the diagnostic changes while the image stays fixed: axisymmetric-local-moments-v1 contains time-varying one-point statistics, but no spatial phase or radiative T_eff.")
                    HStack(spacing: 8) {
                        Button {
                            model.toggleMRIAnimation()
                        } label: {
                            Image(systemName: model.isMRIAnimating ? "pause.fill" : "play.fill")
                        }
                        .help(model.isMRIAnimating
                            ? "Pause"
                            : (model.mriPlaybackRendersTemporalRadiance ? "Play Radiative T_eff" : "Play Diagnostic Statistics"))
                        .disabled(!model.sourceDataReady || model.isPreparingMRIData)
                        Slider(
                            value: Binding(
                                get: { model.mriTimePhase },
                                set: { model.setMRITimePhase($0) }
                            ),
                            in: 0...1
                        )
                        Text(String(format: "%.3f", model.mriTimePhase))
                            .font(.caption.monospacedDigit())
                            .foregroundStyle(.secondary)
                    }
                    HStack(spacing: 8) {
                        ProgressView(value: min(max(model.mriActivityLevel, 0), 1))
                            .frame(maxWidth: 90)
                        Text(String(
                            format: "normalized max(-BₓBᵧ, 0) %.4f · orbit %.3f",
                            model.mriActivityLevel,
                            model.mriOrbit
                        ))
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(.secondary)
                    }
                }
            }
        }
    }
}

private struct ObserverPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Observer") {
            FormRow("Mode") {
                Picker("", selection: $model.observerMode) {
                    ForEach(ObserverMode.allCases) { mode in
                        Text(mode.title).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            if model.isCameraMode {
                // Menu (not segmented): the intent titles are long and get
                // clipped as segments in the narrow controls column.
                FormRow("Output") {
                    Picker("", selection: $model.renderIntentID) {
                        ForEach(model.renderIntents) { intent in
                            Text(intent.title).tag(intent.id)
                        }
                    }
                    .pickerStyle(.menu)
                    .labelsHidden()
                }
                Note(model.selectedIntent?.summary
                    ?? "Unknown camera output intent. Rendering is fail-closed; no camera-rendered fallback is allowed.",
                     color: model.selectedIntent == nil ? .orange : .secondary)
            } else {
                Note("Human-eye output applies safe-viewing, adaptation, and display interpretation after source radiance is formed.")
            }
        }
    }
}

private struct ScienceCertificationPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        let certification = model.selectedScienceCertification
        Panel("Science Certification (independent)",
              info: "Source catalog labels such as recommended or production-candidate never confer scientific certification. Camera output is a separate presentation choice.") {
            FormRow("Evidence") {
                Picker("", selection: $model.scienceCertificationID) {
                    ForEach(model.scienceCertifications) { certification in
                        Text(certification.title).tag(certification.id)
                    }
                }
                .pickerStyle(.menu)
                .labelsHidden()
            }
            FormRow("Ledger") {
                Text(certification.ledgerStatus)
                    .font(.callout.weight(.semibold))
                    .foregroundStyle(
                        certification.admissionStatus == "blocked"
                            ? Color.red
                            : Color.secondary
                    )
            }
            if model.scienceCertificationID != "off" {
                Note(certification.summary)
            }
            if let blocker = certification.blocker {
                Note(blocker, color: .orange)
            }
        }
        .help(certification.summary)
    }
}

private struct EyeInterpreterPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Eye interpreter") {
            FormRow("Photometric") {
                Picker("", selection: $model.eyePhotometric) {
                    ForEach(EyePhotometricMode.allCases) { mode in
                        Text(mode.rawValue).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            Toggle("Neutral-density safe-viewing filter", isOn: $model.useEyeND)
            if model.useEyeND {
                LabeledInputSlider(label: "ND density", value: $model.eyeND, range: 0...8, format: "%.1f")
            }
            Toggle("Override adaptation luminance", isOn: $model.useEyeAdaptation)
            if model.useEyeAdaptation {
                FormRow("Adaptation") {
                    HStack(spacing: 8) {
                        Slider(value: $model.eyeAdaptation, in: 0.1...12000)
                        Text("\(Int(model.eyeAdaptation)) cd/m²")
                            .monospacedDigit()
                            .foregroundStyle(.secondary)
                            .frame(width: 76, alignment: .trailing)
                    }
                }
            }
        }
    }
}

private struct CameraInterpreterPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Camera interpreter") {
            if model.isRawLikeCamera {
                Label("RAW audit disables camera look, flare, DOF, PSF, and display noise. It writes linear32 and RGGB sidecars.", systemImage: "checkmark.seal")
                    .font(.callout)
                    .foregroundStyle(.secondary)
            } else {
                SubHeading("Exposure")
                cameraExposure
                Divider().padding(.vertical, 2)
                SubHeading("Optics & sensor")
                cameraOptics
                Divider().padding(.vertical, 2)
                SubHeading("Look")
                cinematicControls
            }
        }
    }

    private var cameraExposure: some View {
        VStack(alignment: .leading, spacing: 10) {
            // Menu (not segmented): five long titles get clipped as segments in the
            // narrow controls column.
            FormRow("Mode") {
                Picker("", selection: $model.exposureProgram) {
                    ForEach(CameraExposureProgram.allCases) { program in
                        Text(program.title).tag(program)
                    }
                }
                .pickerStyle(.menu)
                .labelsHidden()
                .help(model.exposureProgram.summary)
            }
            FormRow("Precision") {
                Picker("", selection: $model.exposureGranularity) {
                    ForEach(ExposureControlGranularity.allCases) { mode in
                        Text(mode.title).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }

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
            FormRow("Photon noise") {
                Picker("", selection: $model.cameraPhotonNoise) {
                    ForEach(CameraPhotonNoiseMode.allCases) { mode in
                        Text(mode.rawValue).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            LabeledInputSlider(label: "Photon scale", value: $model.cameraPhotonScale, range: 0.1...5.0, format: "%.2f")
            DisclosureGroup("Display-domain noise (expert)") {
                VStack(alignment: .leading, spacing: 8) {
                    LabeledInputSlider(label: "Read noise", value: $model.readNoise, range: 0...0.1, format: "%.3f")
                    LabeledInputSlider(label: "Shot noise", value: $model.shotNoise, range: 0...0.1, format: "%.3f")
                }
                .padding(.top, 6)
            }
            .font(.callout)
        }
    }

    private var cinematicControls: some View {
        VStack(alignment: .leading, spacing: 10) {
            Toggle("Color grading / tone curve", isOn: $model.enableColorGrade)
            Toggle("Experimental cinematic controls", isOn: $model.allowExperimentalCinematicControls)
            if model.allowExperimentalCinematicControls {
                Toggle("Cinematic flare / glare", isOn: $model.enableCinematicEffects)
                LabeledInputSlider(label: "Flare", value: $model.flareStrength, range: 0...1, format: "%.2f")
                    .disabled(!model.enableCinematicEffects)

                Toggle("Depth of field", isOn: $model.enableDepthOfField)
                if model.enableDepthOfField {
                    LabeledInputSlider(label: "Focus depth", value: $model.focusDepth, range: 1...80, format: "%.1f")
                }

                LabeledInputSlider(label: "Motion", value: $model.motionBlurSamples, range: 1...64, format: "%.0f")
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
            FormRow("ISO") {
                HStack(spacing: 8) {
                    Slider(value: $model.iso, in: 50...12800, step: 1)
                    TextField("ISO", value: $model.iso, format: .number.precision(.fractionLength(0)))
                        .textFieldStyle(.roundedBorder)
                        .multilineTextAlignment(.trailing)
                        .frame(width: 58)
                }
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
            FormRow("Shutter") {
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
        FormRow(label) {
            HStack(spacing: 8) {
                Slider(value: $index, in: 0...maxIndex, step: 1)
                Text(valueText)
                    .monospacedDigit()
                    .lineLimit(1)
                    .foregroundStyle(.secondary)
                    .frame(width: 58, alignment: .trailing)
            }
        }
    }
}

/// Left column: scene file, then the physics / observer / interpreter panels.
struct ControlColumn: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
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
    }
}

/// Right column: generated command, run controls and log, final result.
struct RunColumn: View {
    @ObservedObject var model: LauncherModel
    @Binding var commandExpanded: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            CommandPanel(model: model, isExpanded: $commandExpanded)
            ExecutionPanel(model: model)
            ResultPanel(model: model)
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
        Panel("Scene file", accessory: {
            Toggle("", isOn: $model.sceneModeEnabled)
                .toggleStyle(.switch)
                .controlSize(.mini)
                .labelsHidden()
                .help("Render a scene file instead of the panels below")
        }) {
                if !model.sceneModeEnabled {
                    Note("Off: the panels below drive the render. On: a scene file (scenes/*.json) does.")
                } else {
                    Picker("", selection: $model.sceneFile) {
                        ForEach(model.sceneFiles, id: \.self) { file in
                            Text(Self.sceneTitle(file)).tag(file)
                        }
                    }
                    .labelsHidden()
                    .help("Physics, camera and framing come from the scene file")

                    section("Output") {
                        FormRow("Format") {
                            Picker("", selection: $model.sceneOutputFormat) {
                                ForEach(SceneOutputFormat.allCases) { f in Text(f.rawValue).tag(f) }
                            }
                            .labelsHidden()
                        }
                        if model.sceneOutputFormat.isVideo {
                            FormRow("Length") {
                                HStack(spacing: 6) {
                                    TextField("", value: $model.sceneVideoSeconds, format: .number)
                                        .textFieldStyle(.roundedBorder)
                                        .multilineTextAlignment(.trailing)
                                        .frame(width: 60)
                                    Text("seconds").foregroundStyle(.secondary)
                                }
                            }
                            FormRow("Frame rate") {
                                Picker("", selection: $model.sceneVideoFPS) {
                                    Text("24").tag(24.0)
                                    Text("30").tag(30.0)
                                    Text("60").tag(60.0)
                                }
                                .pickerStyle(.segmented)
                                .labelsHidden()
                                .fixedSize()
                            }
                            FormRow("Speed") {
                                Picker("", selection: $model.sceneSpeed) {
                                    ForEach([0.25, 0.5, 1.0, 2.0, 4.0, 8.0], id: \.self) { v in
                                        Text(v == 1 ? "Real time" : String(format: "%g× real time", v)).tag(v)
                                    }
                                }
                                .labelsHidden()
                                .help("Disk rotation speed relative to W13 real time (0.0475758 disk time per 30 fps frame)")
                            }
                            FormRow("Start") {
                                HStack(spacing: 6) {
                                    TextField("", value: $model.sceneVideoStartTime, format: .number)
                                        .textFieldStyle(.roundedBorder)
                                        .frame(width: 90)
                                    Text("disk time").foregroundStyle(.secondary)
                                }
                            }
                        }
                        FormRow("File") {
                            TextField("output.png", text: $model.outputPath)
                                .textFieldStyle(.roundedBorder)
                                .help("A video is written next to this PNG as .mp4; the PNG shows the first frame")
                        }
                        Text(summary)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }

                    section("Look") {
                        FormRow("Look") {
                            Picker("", selection: $model.sceneLook) {
                                ForEach(SceneLookOverride.allCases) { l in Text(l.rawValue).tag(l) }
                            }
                            .labelsHidden()
                        }
                        FormRow("Bloom") {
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
                        FormRow("Diffraction") {
                            Toggle("Off", isOn: $model.sceneDiffractionOff)
                        }
                        FormRow("Exposure") {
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
                        FormRow("Sky") {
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
            SubHeading(title)
            content()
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
        Panel("Final render") {
            FormRow("Quality") {
                Picker("", selection: $model.quality) {
                    ForEach(RenderQuality.allCases) { quality in
                        Text(quality.rawValue).tag(quality)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            FormRow("Size") {
                Picker("", selection: $model.aspect) {
                    ForEach(OutputAspect.allCases) { aspect in
                        Text(aspect.title).tag(aspect)
                    }
                }
                .pickerStyle(.menu)
                .labelsHidden()
            }
            if model.aspect == .custom {
                FormRow("Custom") {
                    HStack(spacing: 6) {
                        TextField("Width", value: $model.customWidth, format: .number)
                            .textFieldStyle(.roundedBorder)
                            .frame(width: 66)
                        Text("×").foregroundStyle(.secondary)
                        TextField("Height", value: $model.customHeight, format: .number)
                            .textFieldStyle(.roundedBorder)
                            .frame(width: 66)
                    }
                }
            }
            FormRow("SSAA") {
                Picker("", selection: $model.ssaa) {
                    ForEach(RenderSampling.allCases) { sampling in
                        Text(sampling.title).tag(sampling)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            FormRow("Temporal AA") {
                Picker("", selection: $model.taaSamples) {
                    Text("Off").tag(1)
                    Text("4×").tag(4)
                    Text("8×").tag(8)
                    Text("16×").tag(16)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .help("Final render only — averages N Halton-jittered passes in linear HDR for smoother edges. Camera-sampling only; physics unchanged. Ignored for the raw-like intent and the live preview.")
            }
            FormRow("Output") {
                TextField("Output path", text: $model.outputPath)
                    .textFieldStyle(.roundedBorder)
            }
            Toggle("Skip build", isOn: $model.noBuild)
        }
    }
}

private struct AdvancedPhysicsPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Advanced",
              info: "Ray-bundle controls affect physical sampling cost and are kept out of the preset path until explicitly opened.") {
            DisclosureGroup("Ray-bundle validation", isExpanded: $model.showAdvancedPhysics) {
                VStack(alignment: .leading, spacing: 10) {
                    FormRow("Ray bundle") {
                        Picker("", selection: $model.rayBundleMode) {
                            ForEach(RayBundleMode.allCases) { mode in
                                Text(mode.title).tag(mode)
                            }
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                    }
                    if model.rayBundleMode == .jacobian {
                        LabeledInputSlider(label: "Jacobian", value: $model.rayBundleJacobianStrength, range: 0...4, format: "%.2f")
                        LabeledInputSlider(label: "Footprint", value: $model.rayBundleFootprintClamp, range: 0...20, format: "%.1f")
                    }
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
        Panel("Command") {
            DisclosureGroup("Show generated command", isExpanded: $isExpanded) {
                Text(model.commandPreview)
                    .font(.system(.caption, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(8)
                    .background(Color.black.opacity(0.25), in: RoundedRectangle(cornerRadius: 6))
                    .padding(.top, 6)
            }
            .font(.callout)
        }
    }
}

private struct ExecutionPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Run") {
            HStack(spacing: 8) {
                Button {
                    model.runRender()
                } label: {
                    Label(model.isRunning ? "Rendering…" : "Render", systemImage: "play.fill")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.borderedProminent)
                .keyboardShortcut(.return, modifiers: .command)
                .disabled(model.isRunning || !model.renderAdmissionReady)
                Button {
                    model.stopRender()
                } label: {
                    Image(systemName: "stop.fill")
                }
                .help("Stop render")
                .disabled(!model.isRunning)
                Menu {
                    Button("Copy generated command") { model.copyCommandToPasteboard() }
                    Button("Reload final result") { model.refreshResult() }
                } label: {
                    Image(systemName: "ellipsis")
                }
                .menuStyle(.borderlessButton)
                .menuIndicator(.hidden)
                .fixedSize()
            }
            VStack(alignment: .leading, spacing: 4) {
                ProgressView(value: model.progressFraction)
                HStack {
                    Text(model.progressLabel)
                    Spacer()
                    Text(model.progressWorkLabel)
                }
                .font(.caption)
                .foregroundStyle(.secondary)
                .lineLimit(1)
            }
            ScrollView {
                Text(model.logText)
                    .font(.system(.caption2, design: .monospaced))
                    .textSelection(.enabled)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(8)
            }
            .frame(minHeight: 120, maxHeight: 220)
            .background(Color.black.opacity(0.25), in: RoundedRectangle(cornerRadius: 6))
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
        Panel("Preview",
              info: "The preview runs the SAME renderer as Final Render — identical physics, disk model and colour science — only at lower resolution. Viewpoint changes are independent static observer poses, not a moving-observer worldline; each change renders a quick pass, then a sharper one.",
              accessory: {
                  Button {
                      model.renderPreviewNow()
                  } label: {
                      Label("Render", systemImage: "bolt.fill")
                          .font(.caption)
                  }
                  .buttonStyle(.borderless)
                  .disabled(model.isPreviewRendering || !model.sourceDataReady)
                  .help("Render preview now")
              }) {
            FormRow("Quality") {
                Picker("", selection: $model.previewQuality) {
                    ForEach(PreviewQuality.allCases) { quality in
                        Text(quality.title).tag(quality)
                    }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            Toggle("Re-render automatically", isOn: $model.autoPreview)
            HStack {
                SubHeading("Viewpoint")
                Spacer()
                Button {
                    model.resetPreviewCamera()
                } label: {
                    Label("Reset", systemImage: "arrow.counterclockwise")
                        .font(.caption)
                }
                .buttonStyle(.borderless)
            }
            cameraControls
        }
    }

    private var cameraControls: some View {
        VStack(alignment: .leading, spacing: 8) {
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
                format: "%.0f°"
            )
            PreviewSlider(
                label: "Elevation",
                value: Binding(
                    get: { model.camera.state.elevationDegrees },
                    set: { model.setPreviewElevation($0) }
                ),
                range: -86...86,
                format: "%.0f°"
            )
            PreviewSlider(
                label: "FOV",
                value: Binding(
                    get: { Double(model.camera.state.fov) },
                    set: { model.setPreviewFov($0) }
                ),
                range: 14...110,
                format: "%.0f°"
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
        FormRow(label) {
            HStack(spacing: 8) {
                Slider(value: $value, in: range)
                    .controlSize(.small)
                Text(String(format: format, value))
                    .monospacedDigit()
                    .foregroundStyle(.secondary)
                    .frame(width: 44, alignment: .trailing)
            }
        }
    }
}

private struct ResultPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Result", accessory: {
            Button {
                model.revealOutput()
            } label: {
                Image(systemName: "folder")
                    .font(.caption)
            }
            .buttonStyle(.borderless)
            .help("Reveal final output in Finder")
        }) {
            ZStack {
                RoundedRectangle(cornerRadius: 8)
                    .fill(.black)
                if let image = model.resultImage {
                    Image(nsImage: image)
                        .resizable()
                        .scaledToFit()
                        .padding(6)
                } else {
                    VStack(spacing: 8) {
                        Image(systemName: "photo.on.rectangle")
                            .font(.title)
                        Text(model.resultStatus)
                            .font(.caption)
                            .multilineTextAlignment(.center)
                    }
                    .foregroundStyle(.secondary)
                    .padding()
                }
            }
            .frame(maxWidth: .infinity, minHeight: 180)
            if model.resultImage != nil {
                Text(model.resultStatus)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Text(model.outputPath)
                .font(.system(.caption2, design: .monospaced))
                .textSelection(.enabled)
                .foregroundStyle(.tertiary)
                .lineLimit(1)
                .truncationMode(.head)
        }
    }
}

private struct LabeledInputSlider: View {
    let label: String
    @Binding var value: Double
    let range: ClosedRange<Double>
    var format: String = "%.2f"

    var body: some View {
        FormRow(label) {
            HStack(spacing: 8) {
                Slider(value: $value, in: range)
                    .controlSize(.small)
                TextField(label, value: $value, format: .number)
                    .textFieldStyle(.roundedBorder)
                    .multilineTextAlignment(.trailing)
                    .frame(width: 58)
            }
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
