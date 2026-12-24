import SwiftUI
import UniformTypeIdentifiers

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
        .onAppear {
            if model.sceneModeEnabled, let base = model.composer.baseScene {
                model.loadComposerScene(base)
            }
            model.requestPreviewRender()
        }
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
            Picker("", selection: $model.workflow) {
                ForEach(LauncherWorkflow.allCases) { w in Text(w.rawValue).tag(w) }
            }
            .pickerStyle(.segmented)
            .labelsHidden()
            .fixedSize()
            .help("Composer: scene-file structure, renders the Release renderer directly. Classic: the source catalog through run_pipeline.sh (MRI bootstrap data, science certification).")
            if model.sceneModeEnabled {
                WorkflowStep(title: "Physics", detail: physicsDetail, isActive: true)
                chevron
                WorkflowStep(title: "Observer", detail: observerDetail, isActive: true)
                chevron
                WorkflowStep(title: "Interpreter", detail: interpreterDetail, isActive: true)
                chevron
                WorkflowStep(title: "Output", detail: outputDetail, isActive: model.isRunning)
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

    private var physicsDetail: String {
        let m = model.composerMatter
        let metric = m?.lockedMetric ?? model.composer.metric
        let spin = m?.lockedSpin ?? model.composer.spin
        let bh = metric == "kerr" ? String(format: "Kerr a=%.2g", spin) : "Schwarzschild"
        return "\(m?.title ?? "?") · \(bh)"
    }

    private var observerDetail: String {
        String(format: "r=%.1f · %.1f° · fov %.0f°", Double(model.camera.state.radius),
               model.camera.state.elevationDegrees, Double(model.camera.state.fov))
    }

    private var interpreterDetail: String {
        switch model.composer.presentation {
        case .cinema: return "Cinema · \(model.composer.look.title)"
        case .eye: return "Human eye"
        case .scientific: return "Scientific · linear"
        }
    }

    private var outputDetail: String {
        if model.isRunning { return "Rendering…" }
        let (w, h) = model.composer.outputSize
        return "\(w)×\(h) · \(model.composer.format.rawValue)"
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

/// Left column: the composer (scene-file sections) or the Classic panels.
struct ControlColumn: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            if model.sceneModeEnabled {
                ComposerScenePanel(model: model)
                ComposerPhysicsPanel(model: model)
                ComposerObserverPanel(model: model)
                ComposerInterpreterPanel(model: model)
                ComposerOutputPanel(model: model)
                ComposerAdvancedPanel(model: model)
            } else {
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

// MARK: - Composer panels (scene-file structure)

private func sceneTitle(_ file: String) -> String {
    let base = ((file as NSString).lastPathComponent as NSString).deletingPathExtension
    return base.replacingOccurrences(of: "_", with: " ")
        .replacingOccurrences(of: "w13 hero", with: "W13 hero")
        .replacingOccurrences(of: "1080p", with: "· 1080p")
        .replacingOccurrences(of: "video 4k", with: "· 4K video")
        .replacingOccurrences(of: " 4k", with: " · 4K")
}

/// Start from a scene file; save the composition as one.
private struct ComposerScenePanel: View {
    @ObservedObject var model: LauncherModel
    @State private var saveMessage: String?

    var body: some View {
        Panel("Scene",
              info: "The composer has the structure of a scene file (scenes/*.json): matter, physics, observer, interpreter and output. Start from a scene to load all of its values, change what you need, and save the result as a new scene that run_scene.sh or the renderer's --scene can run.") {
            FormRow("Start from") {
                Menu {
                    Button("None — start from defaults") { model.startBlankComposition() }
                    Divider()
                    ForEach(model.sceneFiles, id: \.self) { file in
                        Button(sceneTitle(file)) { model.loadComposerScene(file) }
                    }
                } label: {
                    Text(model.composer.baseScene.map(sceneTitle) ?? "None")
                }
                .fixedSize()
            }
            HStack(spacing: 8) {
                Button {
                    if let base = model.composer.baseScene { model.loadComposerScene(base) } else { model.startBlankComposition() }
                } label: {
                    Label("Revert", systemImage: "arrow.uturn.backward")
                }
                .help("Reload every value from the scene file (or the defaults)")
                Button {
                    save()
                } label: {
                    Label("Save as scene…", systemImage: "square.and.arrow.down")
                }
                .help("Write this composition as a self-contained scene file")
            }
            .controlSize(.small)
            if let saveMessage {
                Note(saveMessage)
            }
        }
    }

    private func save() {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.json]
        panel.directoryURL = ProjectPaths.repositoryRoot.appendingPathComponent("scenes")
        panel.nameFieldStringValue = "my_scene.json"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        if let error = model.saveComposerScene(to: url) {
            saveMessage = "Save failed: \(error)"
        } else {
            saveMessage = "Saved \(url.lastPathComponent). Run it with run_scene.sh -- --scene \(url.lastPathComponent)"
        }
    }
}

private struct ComposerPhysicsPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Physics") {
            FormRow("Matter") {
                Picker("", selection: $model.composer.matterID) {
                    Section("Data-backed") {
                        ForEach(model.composerMatters.filter { $0.group == .data }) { m in
                            Text(m.title).tag(m.id)
                        }
                    }
                    Section("Analytic") {
                        ForEach(model.composerMatters.filter { $0.group == .analytic }) { m in
                            Text(m.title).tag(m.id)
                        }
                    }
                }
                .labelsHidden()
            }
            if let matter = model.composerMatter {
                Note(matter.summary)
                Text(matter.status)
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }
            FormRow("Metric") {
                if let locked = model.composerMatter?.lockedMetric {
                    Text("\(locked == "kerr" ? "Kerr" : "Schwarzschild")  (fixed by the model)")
                        .foregroundStyle(.secondary)
                        .help("This matter model only exists in this metric. Pick an analytic model to choose Schwarzschild or Kerr.")
                } else {
                    Picker("", selection: $model.composer.metric) {
                        Text("Schwarzschild").tag("schwarzschild")
                        Text("Kerr").tag("kerr")
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                }
            }
            if (model.composerMatter?.lockedMetric ?? model.composer.metric) == "kerr" {
                FormRow("Spin") {
                    if let locked = model.composerMatter?.lockedSpin {
                        Text(String(format: "%.2g  (fixed by the data)", locked))
                            .foregroundStyle(.secondary)
                    } else {
                        HStack(spacing: 8) {
                            Slider(value: $model.composer.spin, in: 0...0.998)
                                .controlSize(.small)
                            TextField("", value: $model.composer.spin, format: .number.precision(.fractionLength(0...3)))
                                .textFieldStyle(.roundedBorder)
                                .multilineTextAlignment(.trailing)
                                .frame(width: 58)
                        }
                    }
                }
            }
            FormRow("Disk radius") {
                HStack(spacing: 6) {
                    TextField("default", text: $model.composer.rcp)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 70)
                    Text("r_s, outer edge").foregroundStyle(.secondary)
                }
            }
        }
    }
}

private struct ComposerObserverPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Observer", accessory: {
            Button {
                model.resetPreviewCamera()
            } label: {
                Label("Reset", systemImage: "arrow.counterclockwise").font(.caption)
            }
            .buttonStyle(.borderless)
            .help("Back to the scene's camera")
        }) {
            PreviewSlider(label: "Distance",
                          value: Binding(get: { Double(model.camera.state.radius) },
                                         set: { model.setPreviewRadius($0) }),
                          range: Double(model.camera.minRadius)...Double(model.camera.maxRadius),
                          format: "%.1f")
            PreviewSlider(label: "Azimuth",
                          value: Binding(get: {
                              let d = model.camera.state.azimuthDegrees
                              return d - 360.0 * (d / 360.0).rounded()
                          }, set: { model.setPreviewAzimuth($0) }),
                          range: -180...180, format: "%.0f°")
            PreviewSlider(label: "Elevation",
                          value: Binding(get: { model.camera.state.elevationDegrees },
                                         set: { model.setPreviewElevation($0) }),
                          range: -86...86, format: "%.1f°")
            PreviewSlider(label: "FOV",
                          value: Binding(get: { Double(model.camera.state.fov) },
                                         set: { model.setPreviewFov($0) }),
                          range: 14...110, format: "%.1f°")
            FormRow("Disk time") {
                HStack(spacing: 6) {
                    TextField("", value: $model.composer.diskTime, format: .number)
                        .textFieldStyle(.roundedBorder)
                        .frame(width: 80)
                    Text(model.composer.format.isVideo ? "first video frame" : "snapshot")
                        .foregroundStyle(.secondary)
                }
            }
        }
    }
}

private struct ComposerInterpreterPanel: View {
    @ObservedObject var model: LauncherModel

    private func cameraField(_ title: String, _ text: Binding<String>, _ help: String) -> some View {
        HStack(spacing: 4) {
            Text(title).foregroundStyle(.secondary).fixedSize()
            TextField("", text: text).textFieldStyle(.roundedBorder).frame(width: 52)
        }
        .help(help)
    }

    var body: some View {
        Panel("Interpreter",
              info: "Everything here acts after the physical radiance is formed: presentation, look, exposure and optics. None of it changes the physics.") {
            FormRow("Presentation") {
                Picker("", selection: $model.composer.presentation) {
                    ForEach(ComposerPresentation.allCases) { p in Text(p.rawValue).tag(p) }
                }
                .pickerStyle(.segmented)
                .labelsHidden()
            }
            switch model.composer.presentation {
            case .cinema:
                FormRow("Look") {
                    Picker("", selection: $model.composer.look) {
                        ForEach(ComposerLook.allCases) { l in Text(l.title).tag(l) }
                    }
                    .labelsHidden()
                    .fixedSize()
                }
                if model.composer.look.isPhysicalCamera {
                    Note("Lens glow, vignette and sensor noise come from the physical camera.")
                } else {
                    FormRow("Bloom") {
                        HStack(spacing: 6) {
                            Toggle("", isOn: Binding(
                                get: { model.composer.bloomRadius != nil },
                                set: { model.composer.bloomRadius = $0 ? (model.composer.bloomRadius ?? 32) : nil }))
                                .labelsHidden()
                                .help("Set the bloom radius; off uses the look's default")
                            if let r = model.composer.bloomRadius {
                                Slider(value: Binding(get: { r }, set: { model.composer.bloomRadius = $0.rounded() }),
                                       in: 1...256)
                                    .controlSize(.small)
                                Text(String(format: "%.0f px", r))
                                    .monospacedDigit()
                                    .foregroundStyle(.secondary)
                                    .frame(width: 48, alignment: .trailing)
                            } else {
                                Text("Look default").foregroundStyle(.secondary)
                            }
                        }
                    }
                    FormRow("Diffraction") {
                        Toggle("Off", isOn: $model.composer.diffractionOff)
                    }
                }
            case .eye:
                Note("Human-eye output: photopic/mesopic adaptation and safe viewing, realistic look.")
            case .scientific:
                Note("Linear, display-neutral output for measurement.")
            }
            if model.composer.presentation != .eye {
                FormRow("Exposure") {
                    VStack(alignment: .leading, spacing: 6) {
                        Picker("", selection: Binding(get: { model.composer.activeExposure },
                                                      set: { model.composer.exposure = $0 })) {
                            ForEach(ComposerExposure.allCases.filter { $0 != .manual || model.composer.isFilmCamera }) { e in
                                Text(e.rawValue).tag(e)
                            }
                        }
                        .pickerStyle(.segmented)
                        .labelsHidden()
                        .fixedSize()
                        if model.composer.activeExposure == .fixed {
                            TextField("", text: $model.composer.exposureValue)
                                .textFieldStyle(.roundedBorder)
                                .help("Scene-linear multiplier (--exposure). 5.383e-09 is the W13 hero video value; a fixed value keeps a video from flickering.")
                        }
                    }
                }
            }
            if model.composer.isFilmCamera {
                FormRow("Camera") {
                    HStack(spacing: 10) {
                        cameraField("f/", $model.composer.camera.fNumber, "Aperture, 2 to 22. Changes the lens flare and glare; in Manual also the exposure.")
                        cameraField("ISO", $model.composer.camera.iso, "100 to 25600. A higher ISO has more grain; in Manual the picture also gets brighter.")
                        if model.composer.activeExposure == .manual {
                            cameraField("Shutter", $model.composer.camera.shutter, "Exposure time in seconds, such as 1/48. Longer is brighter; it adds no motion blur by itself.")
                            cameraField("ND", $model.composer.camera.nd, "Neutral density filter in stops, 0 to 40. One stop more halves the light. The render log prints the ND that the light meter would choose.")
                        }
                    }
                }
            }
            FormRow("Sky") {
                Picker("", selection: $model.composer.sky) {
                    ForEach(ComposerSky.allCases) { b in Text(b.rawValue).tag(b) }
                }
                .labelsHidden()
                .fixedSize()
            }
            if model.composer.sky == .catalogDisplay {
                FormRow("Star gain") {
                    HStack(spacing: 8) {
                        Slider(value: Binding(get: { log10(model.composer.skyGain) },
                                              set: { model.composer.skyGain = (pow(10, $0) * 10).rounded() / 10 }),
                               in: 0...3.3)
                            .controlSize(.small)
                        Text(String(format: "%g×", model.composer.skyGain))
                            .monospacedDigit()
                            .foregroundStyle(.secondary)
                            .frame(width: 56, alignment: .trailing)
                    }
                    .help("Display gain on the catalog stars only (--sky-catalog-gain); the disk and the physics are unchanged. 20× is the renderer default.")
                }
                Note("A display choice: real catalog stars, lensed by the hole, brightened so they show next to the disk. At physical brightness (Absolute) they are about 15 stops too faint at this exposure. While you drag, the small preview frames show stars as patches; the settled preview is rendered at least 960 px wide, where they are points.")
            }
        }
    }
}

private struct ComposerOutputPanel: View {
    @ObservedObject var model: LauncherModel

    var body: some View {
        Panel("Output") {
            FormRow("Format") {
                Picker("", selection: $model.composer.format) {
                    ForEach(SceneOutputFormat.allCases) { f in Text(f.rawValue).tag(f) }
                }
                .labelsHidden()
                .fixedSize()
            }
            FormRow("Size") {
                Picker("", selection: $model.composer.resolution) {
                    ForEach(ComposerResolution.allCases) { r in Text(r.rawValue).tag(r) }
                }
                .labelsHidden()
                .fixedSize()
            }
            if model.composer.resolution == .custom {
                FormRow("Custom") {
                    HStack(spacing: 6) {
                        TextField("W", value: $model.composer.customWidth, format: .number)
                            .textFieldStyle(.roundedBorder).frame(width: 66)
                        Text("×").foregroundStyle(.secondary)
                        TextField("H", value: $model.composer.customHeight, format: .number)
                            .textFieldStyle(.roundedBorder).frame(width: 66)
                    }
                }
            }
            FormRow("Supersample") {
                Picker("", selection: $model.composer.supersample) {
                    Text("1×").tag(1)
                    Text("2×").tag(2)
                    Text("4×").tag(4)
                }
                .pickerStyle(.segmented)
                .labelsHidden()
                .fixedSize()
                .help("Traced at N× the size and averaged down (--downsample)")
            }
            if model.composer.format.isVideo {
                FormRow("Length") {
                    HStack(spacing: 6) {
                        TextField("", value: $model.composer.videoSeconds, format: .number)
                            .textFieldStyle(.roundedBorder)
                            .multilineTextAlignment(.trailing)
                            .frame(width: 60)
                        Text("seconds").foregroundStyle(.secondary)
                    }
                }
                FormRow("Frame rate") {
                    Picker("", selection: $model.composer.videoFPS) {
                        Text("24").tag(24.0)
                        Text("30").tag(30.0)
                        Text("60").tag(60.0)
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                    .fixedSize()
                }
                FormRow("Speed") {
                    Picker("", selection: $model.composer.speed) {
                        ForEach([0.25, 0.5, 1.0, 2.0, 4.0, 8.0], id: \.self) { v in
                            Text(v == 1 ? "Real time" : String(format: "%g× real time", v)).tag(v)
                        }
                    }
                    .labelsHidden()
                    .fixedSize()
                    .help("Disk rotation speed relative to its real rate, which the renderer computes from the black-hole mass")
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
            if let reason = model.composerAdmissionError {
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

    private var summary: String {
        let (w, h) = model.composer.outputSize
        let ss = model.composer.supersample
        let name = ((model.outputPath as NSString).deletingPathExtension as NSString).lastPathComponent
        let size = ss > 1 ? "\(w)×\(h), traced at \(w * ss)×\(h * ss)" : "\(w)×\(h)"
        if model.composer.format.isVideo {
            let n = Composer.videoFrameCount(model.composer)
            let kind = model.composer.format == .videoHDR ? "HDR10" : "SDR 10-bit"
            return "\(size) · \(n) frames · \(kind) → \(name).mp4"
        }
        switch model.composer.format {
        case .png16HDR: return "\(size) · HDR10 PNG (PQ, 1000 nits)"
        case .png16: return "\(size) · 16-bit PNG"
        default: return "\(size) · 8-bit PNG"
        }
    }
}

private struct ComposerAdvancedPanel: View {
    @ObservedObject var model: LauncherModel
    @State private var expanded = false

    var body: some View {
        Panel("Advanced") {
            DisclosureGroup("Data, catalogs and build", isExpanded: $expanded) {
                VStack(alignment: .leading, spacing: 8) {
                    pathField("MRI V2 library", text: $model.sceneMRILibraryPath)
                    pathField("Sky catalog", text: $model.sceneSkyCatalogPath)
                    Toggle("Skip build", isOn: $model.noBuild)
                }
                .padding(.top, 6)
            }
            .font(.callout)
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
            if !model.sceneModeEnabled {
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
