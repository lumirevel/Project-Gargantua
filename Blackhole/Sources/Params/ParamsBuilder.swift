import Foundation
import Metal

struct BuiltParams {
    var rawArguments: [String]
    var runRegression: Bool
    var printPackedLayout: Bool
    var validatePackedABI: Bool
    var dumpPackedParamsPath: String
    var resolvedConfig: ResolvedRenderConfig?
    var packedParams: PackedParams?
}

enum ParamsBuilder {
    @inline(__always)
    static func build(from logical: LogicalParams) -> BuiltParams {
        if logical.runRegression || logical.printPackedLayout || logical.validatePackedABI {
            return BuiltParams(
                rawArguments: logical.rawArguments,
                runRegression: logical.runRegression,
                printPackedLayout: logical.printPackedLayout,
                validatePackedABI: logical.validatePackedABI,
                dumpPackedParamsPath: logical.dumpPackedParamsPath,
                resolvedConfig: nil,
                packedParams: nil
            )
        }

        setCLIArguments(logical.rawArguments)
    ParamsBuilderAssets.validateRemovedFlags(cliArguments: cliArguments)

    let width = intArg("--width", default: 1200)
    let height = intArg("--height", default: 1200)
    let preset = stringArg("--preset", default: "balanced").lowercased()
    let presetDefaults = ParamsBuilderRuntime.resolvePresetDefaults(preset: preset)
    let camXFactor = doubleArg("--camX", default: presetDefaults.camX)
    let camYFactor = doubleArg("--camY", default: presetDefaults.camY)
    let camZFactor = doubleArg("--camZ", default: presetDefaults.camZ)
    let fovDeg = doubleArg("--fov", default: presetDefaults.fov)
    let rollDeg = doubleArg("--roll", default: presetDefaults.roll)
    let rcp = doubleArg("--rcp", default: presetDefaults.rcp)
    let diskHFactor = doubleArg("--diskH", default: presetDefaults.diskH)
    // The scientific/raw presentations are convergence products, not preview
    // presets.  GEO-STEP-DIAG-1 showed that the legacy 1600-step default left
    // otherwise valid Kerr rays at the affine step limit, while every such ray
    // resolved at 2x and the 2x/4x terminal masks agreed.  Keep an explicit
    // --maxSteps authoritative, but give audit presentations the converged
    // lower bound by default.
    let requestedPresentation = stringArg("--presentation-mode", default: "").lowercased()
    let auditPresentation = [
        "scientific", "science", "master",
        "camera-raw", "camera_raw", "raw", "raw-like", "rawlike"
    ].contains(requestedPresentation)
    let defaultMaxSteps = auditPresentation ? max(presetDefaults.maxSteps, 3200) : presetDefaults.maxSteps
    let maxStepsArg = intArg("--maxSteps", default: defaultMaxSteps)
    let rawOutputPath = stringArg("--output", default: "blackhole_gpu.png")
    let explicitImageOutPath = stringArg("--image-out", default: "")
    let runtimeIO = ParamsBuilderAssets.resolveRuntimeIO(
        cliArguments: cliArguments,
        rawOutputPath: rawOutputPath,
        explicitImageOutPath: explicitImageOutPath
    )
    let composeGPU = runtimeIO.composeGPU
    let gpuFullCompose = runtimeIO.gpuFullCompose
    let discardCollisionOutput = runtimeIO.discardCollisionOutput
    let linear32Intermediate = runtimeIO.linear32Intermediate
    let linear32OutPath = runtimeIO.linear32OutPath
    let composeHDRInputPath = runtimeIO.composeHDRInputPath
    let outPath = runtimeIO.outPath
    let imageOutPath = runtimeIO.imageOutPath
    let traceHDRDirectMode = runtimeIO.traceHDRDirectMode
    let downsampleArg = max(1, intArg("--downsample", default: 1))
    ParamsBuilderRuntime.validateDownsample(downsampleArg)
    // Sub-pixel-jitter temporal AA pass count (1 = off). Clamped to a sane range.
    let taaSamplesArg = max(1, min(64, intArg("--taa-samples", default: 1)))
    let metricSettings = ParamsBuilderRuntime.resolveMetricSettings()
    let metricName = metricSettings.metricName
    let metricArg = metricSettings.metricArg
    let spectralEncoding = "gfactor_v1"
    let hArg = metricSettings.hArg
    let spinArg = metricSettings.spinArg
    let kerrSubstepsArg = metricSettings.kerrSubstepsArg
    let kerrTolArg = metricSettings.kerrTolArg
    let kerrEscapeMultArg = metricSettings.kerrEscapeMultArg
    let kerrRadialScaleArg = metricSettings.kerrRadialScaleArg
    let kerrAzimuthScaleArg = metricSettings.kerrAzimuthScaleArg
    let kerrImpactScaleArg = metricSettings.kerrImpactScaleArg
    if let optionIndex = cliArguments.firstIndex(
        of: "--geodesic-integrator"
    ) {
        if optionIndex + 1 >= cliArguments.count ||
            cliArguments[optionIndex + 1].hasPrefix("--") {
            fail("--geodesic-integrator requires a value", code: 2)
        }
    }
    let geodesicIntegratorRaw =
        stringArg("--geodesic-integrator", default: "legacy").lowercased()
    let geodesicIntegratorName: String
    let ksPrimaryCandidateEnabled: Bool
    switch geodesicIntegratorRaw {
    case "legacy", "default", "bl", "boyer-lindquist":
        geodesicIntegratorName = "legacy"
        ksPrimaryCandidateEnabled = false
    case "cartesian-ks-candidate", "ks-candidate":
        geodesicIntegratorName = "cartesian-ks-candidate"
        ksPrimaryCandidateEnabled = true
    default:
        fail(
            "--geodesic-integrator must be legacy or cartesian-ks-candidate",
            code: 2
        )
    }
    // Production chart for Kerr razor-thin surface rays.  "ks" integrates
    // primary rays in the horizon- and axis-regular outgoing Cartesian
    // Kerr-Schild chart and maps only the disk event back to Boyer-Lindquist.
    // "auto" (default) resolves below, once the source and admission lane
    // are known.
    let kerrChartRaw = stringArg("--kerr-chart", default: "auto").lowercased()
    let kerrChartRequested: UInt32?
    switch kerrChartRaw {
    case "auto":
        kerrChartRequested = nil
    case "bl", "boyer-lindquist", "legacy":
        kerrChartRequested = 0
    case "ks", "kerr-schild", "cartesian-ks":
        kerrChartRequested = 1
    default:
        fail("--kerr-chart must be auto, bl or ks", code: 2)
    }
    ParamsBuilderDiagnostics.emitDeprecatedWarnings(kerrImpactScaleArg: kerrImpactScaleArg)
    let diskFlowTimeArg = doubleArg("--disk-time", default: 0.0)
    let diskOrbitalBoostArg = max(0.0, doubleArg("--disk-orbital-boost", default: 1.0))
    let diskRadialDriftArg = max(0.0, doubleArg("--disk-radial-drift", default: 0.02))
    let diskTurbulenceArg = max(0.0, doubleArg("--disk-turbulence", default: 0.30))
    let diskOrbitalBoostInnerArg = max(0.0, doubleArg("--disk-orbital-boost-inner", default: diskOrbitalBoostArg))
    let diskOrbitalBoostOuterArg = max(0.0, doubleArg("--disk-orbital-boost-outer", default: diskOrbitalBoostArg))
    let diskRadialDriftInnerArg = max(0.0, doubleArg("--disk-radial-drift-inner", default: diskRadialDriftArg))
    let diskRadialDriftOuterArg = max(0.0, doubleArg("--disk-radial-drift-outer", default: diskRadialDriftArg))
    let diskTurbulenceInnerArg = max(0.0, doubleArg("--disk-turbulence-inner", default: diskTurbulenceArg))
    let diskTurbulenceOuterArg = max(0.0, doubleArg("--disk-turbulence-outer", default: diskTurbulenceArg))
    let diskFlowStepArg = max(0.03, doubleArg("--disk-flow-step", default: 0.22))
    let diskFlowStepsArg = max(2, min(24, intArg("--disk-flow-steps", default: 8)))
    let diskModeRaw = stringArg("--disk-mode", default: "").lowercased()
    let diskPhysicsProfileRaw = stringArg("--disk-physics", default: "").lowercased()
    let diskPhysicsLegacyRaw = stringArg("--disk-physics-mode", default: "").lowercased()
    let diskPhysicsSelection = ParamsBuilderPolicy.resolveDiskPhysicsSelection(
        cliArguments: cliArguments,
        diskModeRaw: diskModeRaw,
        diskPhysicsProfileRaw: diskPhysicsProfileRaw,
        diskPhysicsLegacyRaw: diskPhysicsLegacyRaw
    )
    let diskPhysicsModeID = diskPhysicsSelection.diskPhysicsModeID
    let diskPhysicsModeArg = diskPhysicsSelection.diskPhysicsModeArg
    let diskPhysicsThinProfile = diskPhysicsSelection.diskPhysicsThinProfile
    if diskPhysicsModeID == 3 && maxStepsArg < 1000 {
        FileHandle.standardError.write(Data(
            "warn: GRMHD volume tracing with maxSteps=\(maxStepsArg) may miss the emitting volume and render black; prefer the preset default or >=1000 for validation renders\n".utf8
        ))
    }
    var diskRadiativeEfficiencyArg = min(max(doubleArgAny(["--eta", "--disk-radiative-efficiency"], default: 0.1), 0.01), 0.42)
    // EXPERIMENTAL (exp/mri-eddy-calibrated-v2): on mri-eddy-volume-v1 the
    // radiative efficiency follows the spin, eta = 1 - E_isco with
    // E_isco = sqrt(1 - 2 / (3 r_isco)) (Novikov-Thorne).  A hand-set eta
    // that disagrees changes the mass inflow at fixed mdot/mdot_Edd and, with
    // it, the scale height and column of the volume (a = 0.92 with the a = 0
    // value 0.0572 ran 2.9x too thick, H/r 0.225), so it is refused.
    // --mri-eddy-physics v1|v2 (default v1).  v2 is the calibrated
    // mri-eddy field (docs/realism/mri_eddy_v2_science_ledger_v1.md) and,
    // on the KS volume route, the relativistic H / alpha-disk column /
    // colour correction, the spin-derived eta and --disk-cloud-relief.  v1
    // keeps every route bit-identical to the pre-v2 renderer.
    let mriEddyPhysicsName = stringArg("--mri-eddy-physics", default: "v1").lowercased()
    var mriEddyPhysicsVersion: Int
    switch mriEddyPhysicsName {
    case "v1": mriEddyPhysicsVersion = 1
    case "v2": mriEddyPhysicsVersion = 2
    default: fail("--mri-eddy-physics must be v1 or v2", code: 2)
    }
    // EXPERIMENTAL (exp/super-eddington-scattering): --disk-radiation-table
    // replaces the KS volume medium by an axisymmetric radiative-GRMHD table
    // (RadiationTableV1.swift), selector value 3 in the same Params slot.
    let radiationTablePathArg = stringArg("--disk-radiation-table", default: "")
    let radiationScatteringName = stringArg("--disk-radiation-scattering", default: "full").lowercased()
    guard let radiationScatteringMode = RadiationScatteringModeV1(rawValue: radiationScatteringName) else {
        fail("--disk-radiation-scattering must be full, none or lte", code: 2)
    }
    if !radiationTablePathArg.isEmpty {
        if cliArguments.contains("--mri-eddy-physics") {
            fail("--disk-radiation-table replaces the mri-eddy medium; drop --mri-eddy-physics", code: 2)
        }
        mriEddyPhysicsVersion = 3
    } else if cliArguments.contains("--disk-radiation-scattering") {
        fail("--disk-radiation-scattering applies only with --disk-radiation-table", code: 2)
    }
    if mriEddyPhysicsVersion == 2 && intArg("--disk-volume-ks-v1", default: 0) != 0 && metricArg != 0 {
        let etaNT = 1.0 - (1.0 - 2.0 / (3.0 * diskKerrISCOM(spinArg))).squareRoot()
        let etaGiven = cliArguments.contains("--eta") || cliArguments.contains("--disk-radiative-efficiency")
        if etaGiven && abs(diskRadiativeEfficiencyArg - etaNT) > 5.0e-4 {
            fail(String(format: "mri-eddy-volume-v1: --disk-radiative-efficiency %.4f disagrees with the Novikov-Thorne value %.4f for spin %.4f; drop it (the route derives eta from the spin)", diskRadiativeEfficiencyArg, etaNT, spinArg), code: 2)
        }
        diskRadiativeEfficiencyArg = min(max(etaNT, 0.01), 0.42)
    }
    // --disk-peak-temperature K replaces --disk-mdot-edd: the accretion rate is
    // solved so the Page--Thorne T_eff peak equals K (DiskPeakTemperature.swift).
    let diskPeakTemperatureArg = doubleArg("--disk-peak-temperature", default: 0.0)
    let diskMdotEddArg: Double
    if diskPeakTemperatureArg > 0.0 {
        if cliArguments.contains("--disk-mdot-edd") || cliArguments.contains("--mdot-edd") {
            fail("--disk-peak-temperature and --disk-mdot-edd are mutually exclusive")
        }
        let peakMassKg = max(1e20, doubleArg("--bh-mass", default: 1.0e35))
        guard let solved = diskMdotEddForPeakTemperature(
            targetKelvin: diskPeakTemperatureArg,
            massKg: peakMassKg,
            metric: metricArg,
            spin: spinArg,
            radiativeEfficiency: diskRadiativeEfficiencyArg
        ) else {
            fail("--disk-peak-temperature \(diskPeakTemperatureArg): no positive accretion rate")
        }
        diskMdotEddArg = max(1e-10, solved.mdotEdd)
        var note = String(format: "info: disk peak temperature %.0f K -> mdotEdd=%.4g (T_eff peak at r=%.3f M)",
                          diskPeakTemperatureArg, diskMdotEddArg, solved.peakRadiusM)
        if diskMdotEddArg < 1e-3 {
            // A real disk this far below Eddington is expected to be
            // radiatively inefficient (ADAF), not a thin Page--Thorne disk.
            note += "; below ~1e-3 Eddington a real flow would not stay a thin disk"
        }
        FileHandle.standardError.write(Data((note + "\n").utf8))
    } else {
        diskMdotEddArg = max(1e-10, doubleArgAny(["--mdot-edd", "--disk-mdot-edd"], default: 0.1))
    }
    let hasDiskVolumeArg = diskPhysicsSelection.hasDiskVolumeArg
    let diskPlungeFloorExplicit = cliArguments.contains("--disk-plunge-floor")
    let diskThickScaleExplicit = cliArguments.contains("--thick-scale") || cliArguments.contains("--disk-thick-scale")
    let diskColorFactorExplicit = cliArguments.contains("--fcol") || cliArguments.contains("--disk-color-factor")
    let diskReturningRadExplicit = cliArguments.contains("--disk-returning-rad")
    let diskPrecisionTextureExplicit = cliArguments.contains("--disk-precision-texture")
    let diskCloudCoverageExplicit = cliArguments.contains("--disk-cloud-coverage")
    let diskCloudOpticalDepthExplicit = cliArguments.contains("--cloud-tau") || cliArguments.contains("--disk-cloud-optical-depth")
    let diskCloudPorosityExplicit = cliArguments.contains("--disk-cloud-porosity")
    let diskCloudShadowStrengthExplicit = cliArguments.contains("--disk-cloud-shadow-strength")
    let diskReturnBouncesExplicit = cliArguments.contains("--disk-return-bounces")
    let diskRTStepsExplicit = cliArguments.contains("--rt-steps") || cliArguments.contains("--disk-rt-steps")
    let diskScatteringAlbedoExplicit = cliArguments.contains("--disk-scattering-albedo")
    let diskPlungeFloorRawArg = min(1.0, max(0.0, doubleArg("--disk-plunge-floor", default: 0.0)))
    let diskThickScaleRawArg = max(1.0, doubleArgAny(["--thick-scale", "--disk-thick-scale"], default: 1.0))
    let diskColorFactorRawArg = max(1.0, doubleArgAny(["--fcol", "--disk-color-factor"], default: 1.0))
    let precisionDefaultsEnabled = (diskPhysicsModeID == 2 && !diskPhysicsThinProfile)
    let diskReturningRadRawArg = max(0.0, min(1.0, doubleArg("--disk-returning-rad", default: 0.0)))
    let diskPrecisionTextureRawArg = max(0.0, min(1.0, doubleArg("--disk-precision-texture", default: 0.0)))
    let diskPrecisionCloudsName = stringArg("--disk-precision-clouds", default: (precisionDefaultsEnabled ? "on" : "off")).lowercased()
    let diskPrecisionCloudsEnabled: Bool
    switch diskPrecisionCloudsName {
    case "on", "true", "1", "yes":
        diskPrecisionCloudsEnabled = true
    case "off", "false", "0", "no":
        diskPrecisionCloudsEnabled = false
    default:
        fail("invalid --disk-precision-clouds \(diskPrecisionCloudsName). use on|off")
    }
    let diskCloudCoverageRawArg = max(0.0, min(1.0, doubleArg("--disk-cloud-coverage", default: 0.0)))
    let diskCloudOpticalDepthRawArg = max(0.0, min(12.0, doubleArgAny(["--cloud-tau", "--disk-cloud-optical-depth"], default: 0.0)))
    let diskCloudPorosityRawArg = max(0.0, min(1.0, doubleArg("--disk-cloud-porosity", default: 0.0)))
    let diskCloudShadowStrengthRawArg = max(0.0, min(1.0, doubleArg("--disk-cloud-shadow-strength", default: 0.0)))
    let diskReturnBouncesRawArg = max(1, min(4, intArg("--disk-return-bounces", default: 1)))
    let diskRTStepsRawArg = max(0, min(32, intArgAny(["--rt-steps", "--disk-rt-steps"], default: 0)))
    let diskScatteringAlbedoRawArg = max(0.0, min(1.0, doubleArg("--disk-scattering-albedo", default: 0.0)))
    let diskPolicyInput = DiskPolicyInput(
        diskHFactor: diskHFactor,
        hasDiskVolumeArg: hasDiskVolumeArg,
        precisionThinProfile: diskPhysicsThinProfile,
        plungeFloorRawArg: diskPlungeFloorRawArg,
        plungeFloorExplicit: diskPlungeFloorExplicit,
        thickScaleRawArg: diskThickScaleRawArg,
        thickScaleExplicit: diskThickScaleExplicit,
        colorFactorRawArg: diskColorFactorRawArg,
        colorFactorExplicit: diskColorFactorExplicit,
        returningRadRawArg: diskReturningRadRawArg,
        returningRadExplicit: diskReturningRadExplicit,
        precisionTextureRawArg: diskPrecisionTextureRawArg,
        precisionTextureExplicit: diskPrecisionTextureExplicit,
        precisionCloudsEnabled: diskPrecisionCloudsEnabled,
        cloudCoverageRawArg: diskCloudCoverageRawArg,
        cloudCoverageExplicit: diskCloudCoverageExplicit,
        cloudOpticalDepthRawArg: diskCloudOpticalDepthRawArg,
        cloudOpticalDepthExplicit: diskCloudOpticalDepthExplicit,
        cloudPorosityRawArg: diskCloudPorosityRawArg,
        cloudPorosityExplicit: diskCloudPorosityExplicit,
        cloudShadowStrengthRawArg: diskCloudShadowStrengthRawArg,
        cloudShadowStrengthExplicit: diskCloudShadowStrengthExplicit,
        returnBouncesRawArg: diskReturnBouncesRawArg,
        returnBouncesExplicit: diskReturnBouncesExplicit,
        rtStepsRawArg: diskRTStepsRawArg,
        rtStepsExplicit: diskRTStepsExplicit,
        scatteringAlbedoRawArg: diskScatteringAlbedoRawArg,
        scatteringAlbedoExplicit: diskScatteringAlbedoExplicit
    )
    let accretionModel = AccretionModels.model(for: diskPhysicsModeID)
    let diskPolicy = accretionModel.applyDefaults(input: diskPolicyInput)
    try? accretionModel.validate(output: diskPolicy)
    ParamsBuilderDiagnostics.emit(lines: diskPolicy.infos)
    ParamsBuilderDiagnostics.emit(lines: diskPolicy.warnings)
    let diskPlungeFloorArg = diskPolicy.plungeFloor
    let diskThickScaleArg = diskPolicy.thickScale
    let diskColorFactorArg = diskPolicy.colorFactor
    let diskReturningRadArg = diskPolicy.returningRad
    var diskPrecisionTextureArg = diskPolicy.precisionTexture
    let thickCloudExplicit = diskPolicy.thickCloudExplicit
    // Analytic spectral volume RT (diskVolumeMode 2): LTE gray transfer
    // through the physical disk medium, no volume data files needed. Parsed
    // here so the compose policy treats it as a precision volume
    // (analysisMode 0) and so the clumpy-atmosphere coverage knob bypasses
    // the legacy precision-clouds gate, which zeroes cloud parameters when
    // the Perlin cloud system is off.
    let diskSpectralVolumeName = stringArg("--disk-spectral-volume", default: "off").lowercased()
    let diskSpectralVolumeEnabled: Bool
    switch diskSpectralVolumeName {
    case "on", "true", "1", "yes", "spectral":
        if diskPhysicsModeID != 2 {
            FileHandle.standardError.write(Data("error: --disk-spectral-volume requires --disk-physics precision\n".utf8))
            exit(2)
        }
        diskSpectralVolumeEnabled = true
    case "off", "false", "0", "no":
        diskSpectralVolumeEnabled = false
    default:
        FileHandle.standardError.write(Data("error: invalid --disk-spectral-volume \(diskSpectralVolumeName). use on|off\n".utf8))
        exit(2)
    }
    let diskCloudCoverageArg = diskSpectralVolumeEnabled
        ? max(0.0, min(1.0, doubleArg("--disk-cloud-coverage", default: 0.45)))
        : diskPolicy.cloudCoverage
    let diskCloudOpticalDepthArg = diskPolicy.cloudOpticalDepth
    let diskCloudPorosityArg = diskPolicy.cloudPorosity
    let diskCloudShadowStrengthArg = diskPolicy.cloudShadowStrength
    let diskReturnBouncesArg = diskPolicy.returnBounces
    let diskRTStepsArg = diskPolicy.rtSteps
    let diskScatteringAlbedoArg = diskPolicy.scatteringAlbedo
    let diskModelArg = stringArg("--disk-model", default: "auto").lowercased()
    let diskAtlasStackPathArg = stringArg("--disk-atlas-stack", default: "")
    let diskAtlasPathArg = ParamsBuilderAssets.resolveDiskAtlasBasePath(
        path: stringArg("--disk-atlas", default: ""),
        stackPath: diskAtlasStackPathArg
    )
    let diskAtlasWidthArg = max(0, intArg("--disk-atlas-width", default: 0))
    let diskAtlasHeightArg = max(0, intArg("--disk-atlas-height", default: 0))
    let diskAtlasTempScaleArg = max(0.0, doubleArg("--disk-atlas-temp-scale", default: 1.0))
    let diskAtlasDensityBlendDefault = (diskPhysicsModeID == 1) ? 0.55 : 0.70
    let diskAtlasDensityBlendArg = max(0.0, min(1.0, doubleArg("--disk-atlas-density-blend", default: diskAtlasDensityBlendDefault)))
    let diskAtlasVrScaleArg = max(0.0, doubleArg("--disk-atlas-vr-scale", default: 0.35))
    let diskAtlasVphiScaleArg = max(0.0, doubleArg("--disk-atlas-vphi-scale", default: 1.0))
    let diskAtlasRMinArg = doubleArg("--disk-atlas-r-min", default: -1.0)
    let diskAtlasRMaxArg = doubleArg("--disk-atlas-r-max", default: -1.0)
    let diskAtlasRWarpArg = doubleArg("--disk-atlas-r-warp", default: -1.0)
    let diskVolumePathArg = stringArg("--disk-volume", default: "")
    let diskVol0PathArg = stringArg("--disk-vol0", default: "")
    let diskVol1PathArg = stringArg("--disk-vol1", default: "")
    let diskMetaPathArg = stringArg("--disk-meta", default: "")
    let grmhdUnitsReadbackPath = stringArg("--grmhd-units-readback", default: "")
    let diskVolumeROverrideArg = max(0, intArg("--disk-volume-r", default: 0))
    let diskVolumePhiOverrideArg = max(0, intArg("--disk-volume-phi", default: 0))
    let diskVolumeZOverrideArg = max(0, intArg("--disk-volume-z", default: 0))
    let diskVolumeTauScaleRawArg = max(0.0, doubleArg("--disk-volume-tau-scale", default: hasDiskVolumeArg ? 0.85 : 1.0))
    let diskNuObsHzArg = max(1e6, doubleArgAny(["--nu-obs-hz", "--disk-nu-obs-hz"], default: 230.0e9))
    let diskGrmhdDensityScaleArg = max(0.0, doubleArg("--disk-grmhd-density-scale", default: 1.0))
    let diskGrmhdBScaleArg = max(0.0, doubleArg("--disk-grmhd-b-scale", default: 1.0))
    let diskGrmhdEmissionScaleArg = max(0.0, doubleArg("--disk-grmhd-emission-scale", default: 1.0))
    let diskGrmhdAbsorptionScaleArg = max(0.0, doubleArg("--disk-grmhd-absorption-scale", default: 1.0))
    let diskGrmhdVelScaleArg = max(0.0, doubleArg("--disk-grmhd-vel-scale", default: 1.0))
    let grmhdCovariantTransferRaw = stringArg(
        "--grmhd-covariant-transfer", default: "auto"
    ).lowercased()
    let diskGrmhdDebugName = stringArg("--disk-grmhd-debug", default: "off").lowercased()
    let diskPolarizedRTName = stringArg("--disk-polarized-rt", default: "off").lowercased()
    let diskPolarizationFracArg = min(max(doubleArg("--disk-pol-frac", default: 0.25), 0.0), 0.95)
    let diskFaradayRotScaleArg = doubleArg("--disk-faraday-rot", default: 0.0)
    let diskFaradayConvScaleArg = doubleArg("--disk-faraday-conv", default: 0.0)
    let grmhdPolicy = ParamsBuilderPolicy.resolveGRMHDPolicy(
        diskPhysicsModeID: diskPhysicsModeID,
        diskGrmhdDebugName: diskGrmhdDebugName,
        diskPolarizedRTName: diskPolarizedRTName,
        diskFaradayRotScaleArg: diskFaradayRotScaleArg,
        diskFaradayConvScaleArg: diskFaradayConvScaleArg
    )
    let diskGrmhdDebugID = grmhdPolicy.diskGrmhdDebugID
    let diskPolarizedRTEnabled = grmhdPolicy.diskPolarizedRTEnabled
    let visibleSettings = ParamsBuilderVisible.resolveVisibleSettings(
        cliArguments: cliArguments,
        diskPhysicsModeID: diskPhysicsModeID,
        diskPhysicsModeArg: diskPhysicsModeArg,
        diskGrmhdDebugID: diskGrmhdDebugID,
        diskPrecisionTextureRawArg: diskPrecisionTextureRawArg
    )
    let visibleSamplesArg = visibleSettings.visibleSamplesArg
    let visibleTeffModelName = visibleSettings.visibleTeffModelName
    let visibleTeffT0Arg = visibleSettings.visibleTeffT0Arg
    let visibleTeffR0RsArg = visibleSettings.visibleTeffR0RsArg
    let visibleTeffPArg = visibleSettings.visibleTeffPArg
    let visibleBhMassArg = visibleSettings.visibleBhMassArg
    let visibleMdotArg = visibleSettings.visibleMdotArg
    let visibleRInRsArg = visibleSettings.visibleRInRsArg
    let photosphereRhoThresholdArg = visibleSettings.photosphereRhoThresholdArg
    let visiblePolicyName = visibleSettings.visiblePolicyName
    let visibleEmissionModelName = visibleSettings.visibleEmissionModelName
    let visibleKappaArg = visibleSettings.visibleKappaArg
    let grmhdBranchIsolationName = visibleSettings.grmhdBranchIsolationName
    let grmhdBranchIsolationID = visibleSettings.grmhdBranchIsolationID
    let grmhdTransportAlphaScaleArg = visibleSettings.grmhdTransportAlphaScaleArg
    let grmhdSmoothEmissionScaleArg = visibleSettings.grmhdSmoothEmissionScaleArg
    let grmhdCloudEmissionScaleArg = visibleSettings.grmhdCloudEmissionScaleArg
    let grmhdSmoothWeightName = visibleSettings.grmhdSmoothWeightName
    let grmhdSmoothWeightModeID = visibleSettings.grmhdSmoothWeightModeID
    let pcdDensityExpArg = min(max(doubleArg("--pcd-density-exp", default: 1.15), 0.3), 3.0)
    let pcdEmissivityScaleArg = min(max(doubleArg("--pcd-emissivity-scale", default: 1.0), 0.1), 5.0)
    let pcdOpacityScaleArg = min(max(doubleArg("--pcd-opacity-scale", default: 1.0), 0.0), 6.0)
    let pcdSeedArg = doubleArg("--pcd-seed", default: 1729.0)
    let pcdStructureScaleArg = min(max(doubleArg("--pcd-structure-scale", default: 1.0), 0.2), 3.0)
    let pcdSpiralAmpArg = min(max(doubleArg("--pcd-spiral-amp", default: 0.25), 0.0), 1.0)
    let pcdSpiralPitchArg = min(max(doubleArg("--pcd-spiral-pitch", default: 5.0), 0.5), 14.0)
    let pcdClumpContrastArg = min(max(doubleArg("--pcd-clump-contrast", default: 0.35), 0.0), 1.0)
    let pcdHotCrescentArg = min(max(doubleArg("--pcd-hot-crescent", default: 0.35), 0.0), 1.0)
    let pcdDebugFieldID: UInt32 = {
        switch stringArg("--realism-debug", default: "off").lowercased() {
        case "opacity", "alpha", "radial-tau", "radialtau", "opacity-baseline", "tau-baseline":
            return 1
        case "transfer-saturation", "saturation":
            return 2
        case "spiral", "spiral-wave":
            return 3
        case "clump", "clumps", "cloud", "clouds":
            return 4
        case "hot-crescent", "crescent":
            return 5
        default:
            return 0
        }
    }()
    let thinPhotosphereEnabled = visibleSettings.thinPhotosphereEnabled
    let thinRadialTaperEnabled = visibleSettings.thinRadialTaperEnabled
    let thinHOverRBaseArg = visibleSettings.thinHOverRBaseArg
    let thinHOverRInnerArg = visibleSettings.thinHOverRInnerArg
    let thinHOverROuterArg = visibleSettings.thinHOverROuterArg
    let thinWeightPowerEmissionArg = visibleSettings.thinWeightPowerEmissionArg
    let thinWeightPowerAbsorptionArg = visibleSettings.thinWeightPowerAbsorptionArg
    let coronaLayerEnabled = visibleSettings.coronaLayerEnabled
    let coronaHOverRArg = visibleSettings.coronaHOverRArg
    let coronaWeightPowerArg = visibleSettings.coronaWeightPowerArg
    let visibleThermalTransferModeID = visibleSettings.visibleThermalTransferModeID
    let coolDustToGasArg = visibleSettings.coolDustToGasArg
    let coolDustKappaVArg = visibleSettings.coolDustKappaVArg
    let coolDustBetaArg = visibleSettings.coolDustBetaArg
    let coolDustTSubArg = visibleSettings.coolDustTSubArg
    let coolDustTWidthArg = visibleSettings.coolDustTWidthArg
    let coolGasKappa0Arg = visibleSettings.coolGasKappa0Arg
    let coolGasNuSlopeArg = visibleSettings.coolGasNuSlopeArg
    let coolClumpStrengthArg = visibleSettings.coolClumpStrengthArg
    let visibleModeEnabled = visibleSettings.visibleModeEnabled
    let visibleTeffModelID = visibleSettings.visibleTeffModelID
    let visibleExpressiveMode = visibleSettings.visibleExpressiveMode
    let visibleEmissionModelID = visibleSettings.visibleEmissionModelID
    let visibleSynchAlphaArg = visibleSettings.visibleSynchAlphaArg
    let visibleSynchScaleArg = visibleSettings.visibleSynchScaleArg
    let coolAbsorptionEnabled = visibleSettings.coolAbsorptionEnabled
    diskPrecisionTextureArg = visibleSettings.effectiveDiskPrecisionTextureArg
    let rayBundleName = stringArg("--ray-bundle", default: "off").lowercased()
    let rayBundleJacobianName = stringArg(
        "--ray-bundle-jacobian",
        default: (rayBundleName == "jacobian" || rayBundleName == "jac" || rayBundleName == "bundle+jacobian") ? "on" : "off"
    ).lowercased()
    let rayBundleJacobianStrengthArg = max(0.0, doubleArg("--ray-bundle-jacobian-strength", default: 1.0))
    let rayBundleFootprintClampArg = min(max(doubleArg("--ray-bundle-footprint-clamp", default: 6.0), 0.0), 20.0)
    let rayBundlePolicy = ParamsBuilderPolicy.resolveRayBundlePolicy(
        cliArguments: cliArguments,
        diskPhysicsModeID: diskPhysicsModeID,
        visibleTeffModelID: visibleTeffModelID,
        visibleModeEnabled: visibleModeEnabled,
        diskGrmhdDebugID: diskGrmhdDebugID,
        rayBundleName: rayBundleName,
        rayBundleJacobianName: rayBundleJacobianName
    )
    let rayBundleEnabled = rayBundlePolicy.rayBundleEnabled
    let rayBundleActive = rayBundlePolicy.rayBundleActive
    let rayBundleJacobianActive = rayBundlePolicy.rayBundleJacobianActive
    let tileSizeArg = max(0, intArg("--tile-size", default: 0))
    let traceInFlightOverrideArg = max(0, intArg("--trace-inflight", default: 0))
    let tileSize = ParamsBuilderRuntime.resolveTileSize(
        width: width,
        height: height,
        metricArg: metricArg,
        explicitTileSize: tileSizeArg
    )
    let composeLookSettings = ParamsBuilderRuntime.resolveComposeLookID(
        cliArguments: cliArguments,
        preset: preset,
        diskPhysicsModeID: diskPhysicsModeID
    )
    let composeLook = composeLookSettings.composeLook
    let composeLookID = composeLookSettings.composeLookID
    let visualSettings = ParamsBuilderVisual.resolveVisualSettings(
        diskModelArg: diskModelArg,
        diskPhysicsModeID: diskPhysicsModeID,
        diskPrecisionCloudsEnabled: diskPrecisionCloudsEnabled,
        precisionVolumeEnabled: !diskVolumePathArg.isEmpty || diskSpectralVolumeEnabled,
        diskGrmhdDebugID: diskGrmhdDebugID,
        composeLookID: composeLookID,
        composeGPU: composeGPU,
        gpuFullCompose: gpuFullCompose,
        linear32Intermediate: linear32Intermediate
    )
    let composeDitherArg = visualSettings.composeDitherArg
    let cameraModelName = visualSettings.cameraModelName
    let cameraModelID = visualSettings.cameraModelID
    let cameraProfileName = visualSettings.cameraProfileName
    let cameraProfileID = visualSettings.cameraProfileID
    let realismProfileName = visualSettings.realismProfileName
    let realismProfileID = visualSettings.realismProfileID
    if diskPhysicsModeID == 0 && diskCloudPorosityArg > 0.0 && realismProfileID != 8 {
        fail("--disk-cloud-porosity on the thin disk is the mri-eddy gap model; use --source-model mri-eddy-thin-disk-v1")
    }
    // --disk-time-sweep T0:T1[:DT] --disk-time-sweep-dir DIR
    // Thin route: trace once at --disk-time, then re-compose one frame per sweep
    // time into DIR/f%03d.png. Valid only where the trace record does not
    // depend on time: mri-eddy (profile 8) without porosity, whose gap test
    // runs in the tracer.  KS volume route: every frame is traced, batches
    // share a path cache (docs/realism/27).
    // --disk-time-sweep-seconds S [--disk-time-speed X]: S seconds at
    // --video-fps, from --disk-time, with the disk turning at X times its
    // real rate (default 1). One disk-time unit is sqrt(2) r_s / c seconds of
    // coordinate time (as the shutter window), so the real rate follows from
    // --bh-mass: c / (sqrt(2) r_s) units per second. This is how videos are
    // timed; --disk-time-sweep T0:T1:DT sets the times by hand instead.
    let diskTimeSweepSeconds = doubleArg("--disk-time-sweep-seconds", default: 0)
    let diskTimeSpeed = doubleArg("--disk-time-speed", default: 1)
    let diskTimeSweepSpec: String = {
        let manual = stringArg("--disk-time-sweep", default: "")
        let timed = cliArguments.contains("--disk-time-sweep-seconds")
        if cliArguments.contains("--disk-time-speed") && !timed {
            fail("--disk-time-speed needs --disk-time-sweep-seconds", code: 2)
        }
        guard timed else { return manual }
        guard manual.isEmpty else {
            fail("--disk-time-sweep-seconds and --disk-time-sweep are exclusive", code: 2)
        }
        let fps = doubleArg("--video-fps", default: 30)
        guard diskTimeSweepSeconds > 0, diskTimeSweepSeconds.isFinite, fps > 0, fps.isFinite else {
            fail("--disk-time-sweep-seconds and --video-fps must be > 0", code: 2)
        }
        guard diskTimeSpeed > 0, diskTimeSpeed.isFinite else { fail("--disk-time-speed must be > 0", code: 2) }
        let rs = 2.0 * 6.67430e-11 * visibleBhMassArg / (299_792_458.0 * 299_792_458.0)
        let realPerSecond = 299_792_458.0 / (2.0.squareRoot() * rs)
        let dt = diskTimeSpeed * realPerSecond / fps
        let n = max(1, Int((diskTimeSweepSeconds * fps).rounded()))
        // T1 half a step past the last frame, so rounding never drops it.
        let t1 = diskFlowTimeArg + (Double(n - 1) + 0.5) * dt
        print(String(format: "disk-time-sweep: %d frames, %.6g s at %.6g fps, disk-time step %.9g (%.6g x real time, %.9g disk-time per second)",
                     n, Double(n) / fps, fps, dt, diskTimeSpeed, realPerSecond))
        return String(format: "%.17g:%.17g:%.17g", diskFlowTimeArg, t1, dt)
    }()
    let diskTimeSweepDir = stringArg("--disk-time-sweep-dir", default: "")
    // --disk-time-sweep-start K resumes a sweep: frames K..n-1 of the same
    // T0:T1:DT list, at the same times and with the same global file names.
    let diskTimeSweepStart = intArg("--disk-time-sweep-start", default: 0)
    // --video-out PATH.mp4 [--video-fps F] [--video-crf Q]: the sweep encodes
    // its frames as one HEVC 10-bit video (ffmpeg libx265, BT.709 tags)
    // from 16-bit display values instead of writing f%03d images.
    let videoOutPath = stringArg("--video-out", default: "")
    let videoFPS = doubleArg("--video-fps", default: 30)
    let videoCRF = intArg("--video-crf", default: 16)
    // --image-bit-depth 8|16: bits per channel of PNG output images.
    let imageBitDepth = intArg("--image-bit-depth", default: 8)
    guard imageBitDepth == 8 || imageBitDepth == 16 else {
        fail("--image-bit-depth must be 8 or 16", code: 2)
    }
    // --hdr-output pq [--hdr-ref-white N] [--hdr-peak N] [--hdr-knee F]:
    // HDR10 display encoding of the 16-bit image / --video-out (the 8-bit
    // image stays the SDR picture).
    let hdrOutputSpec = stringArg("--hdr-output", default: "off").lowercased()
    guard hdrOutputSpec == "off" || hdrOutputSpec == "pq" else { fail("--hdr-output must be off or pq", code: 2) }
    let hdrOutputPQ = hdrOutputSpec == "pq"
    let hdrRefWhite = doubleArg("--hdr-ref-white", default: 203)
    let hdrPeak = doubleArg("--hdr-peak", default: 1000)
    let hdrKnee = doubleArg("--hdr-knee", default: 0.5)
    if hdrOutputPQ {
        guard imageBitDepth == 16 || !videoOutPath.isEmpty else {
            fail("--hdr-output pq needs --image-bit-depth 16 or --video-out", code: 2)
        }
        guard hdrRefWhite >= 50, hdrPeak > hdrRefWhite, hdrPeak <= 10000 else {
            fail("--hdr-output pq needs 50 <= --hdr-ref-white < --hdr-peak <= 10000", code: 2)
        }
        guard hdrKnee > 0.05, hdrKnee < 0.95 else { fail("--hdr-knee must be in (0.05, 0.95)", code: 2) }
    }
    if !videoOutPath.isEmpty {
        guard !diskTimeSweepSpec.isEmpty else { fail("--video-out needs --disk-time-sweep", code: 2) }
        guard videoFPS > 0, videoFPS.isFinite else { fail("--video-fps must be > 0", code: 2) }
        guard (0...51).contains(videoCRF) else { fail("--video-crf must be in 0...51", code: 2) }
        guard diskTimeSweepStart == 0 else {
            fail("--video-out cannot resume a sweep (--disk-time-sweep-start); the video must hold every frame", code: 2)
        }
    }
    var diskTimeSweepTimes: [Double] = []
    if !diskTimeSweepSpec.isEmpty {
        let parts = diskTimeSweepSpec.split(separator: ":").map { Double($0.trimmingCharacters(in: .whitespaces)) }
        guard (parts.count == 2 || parts.count == 3), parts.allSatisfy({ $0 != nil && $0!.isFinite }) else {
            fail("--disk-time-sweep must be T0:T1 or T0:T1:DT", code: 2)
        }
        let t0 = parts[0]!, t1 = parts[1]!
        let dt = parts.count == 3 ? parts[2]! : 1.0
        guard dt > 0, t1 >= t0 else { fail("--disk-time-sweep needs DT > 0 and T1 >= T0", code: 2) }
        let span = (t1 - t0) / dt
        let n = Int((span + 1e-9).rounded(.down)) + 1
        guard n >= 1 && n <= 100_000 else { fail("--disk-time-sweep: \(n) frames is out of range", code: 2) }
        let shortfall = (Double(n) - span) * dt
        if shortfall < 1e-3 * dt {
            // T1 written from a rounded n*DT can land just below the last
            // intended frame, which then silently drops out of the video.
            FileHandle.standardError.write(Data(String(
                format: "warn: --disk-time-sweep T1 is %.3g short of frame %d (t=%.9g); that frame is not rendered. Raise T1 if it should be.\n",
                shortfall, n, t0 + Double(n) * dt).utf8))
        }
        diskTimeSweepTimes = (0..<n).map { t0 + Double($0) * dt }
        guard diskTimeSweepStart >= 0 && diskTimeSweepStart < n else {
            fail("--disk-time-sweep-start must be in [0, \(n - 1)] for this \(n)-frame sweep", code: 2)
        }
        if diskTimeSweepDir.isEmpty { fail("--disk-time-sweep requires --disk-time-sweep-dir", code: 2) }
        if realismProfileID != 8 && realismProfileID != 7 {
            fail("--disk-time-sweep supports only --source-model mri-eddy-thin-disk-v1 or an MRI mosaic-time library (the transport must be time-independent)", code: 2)
        }
        // The KS volume sweep traces every frame (docs/realism/27), so the
        // time-dependent gap decision is fine there.
        if diskCloudPorosityArg > 0.0 && intArg("--disk-volume-ks-v1", default: 0) == 0 {
            fail("--disk-time-sweep cannot be combined with --disk-cloud-porosity: the gap decision is made in the tracer and depends on time; render porosity frames one by one", code: 2)
        }
        if cliArguments.contains("--serve") { fail("--disk-time-sweep cannot be combined with --serve", code: 2) }
        if taaSamplesArg != 1 { fail("--disk-time-sweep requires --taa-samples 1", code: 2) }
    } else if cliArguments.contains("--disk-time-sweep-start") {
        fail("--disk-time-sweep-start needs --disk-time-sweep", code: 2)
    }
    let cameraProfileJSONPath = visualSettings.cameraProfileJSONPath
    let cameraPsfSigmaArg = visualSettings.cameraPsfSigmaArg
    let cameraReadNoiseArg = visualSettings.cameraReadNoiseArg
    let cameraShotNoiseArg = visualSettings.cameraShotNoiseArg
    let cameraFlareStrengthArg = visualSettings.cameraFlareStrengthArg
    let cameraFNumberArg = visualSettings.cameraFNumberArg
    let cameraISOArg = visualSettings.cameraISOArg
    let cameraShutterSecondsArg = visualSettings.cameraShutterSecondsArg
    let photographicExposureScale = visualSettings.photographicExposureScale
    let photographicCalibrationName = visualSettings.photographicCalibrationName
    let cameraLuminanceScaleArg = visualSettings.cameraLuminanceScaleArg
    let photometricSaturationLuminance = visualSettings.photometricSaturationLuminance
    let motionBlurSamplesArg = visualSettings.motionBlurSamplesArg
    let motionBlurTimeLapseArg = visualSettings.motionBlurTimeLapseArg
    let eyePhotometricEnabled = visualSettings.eyePhotometricEnabled
    let eyeNDArg = visualSettings.eyeNDArg
    let eyeAdaptationArg = visualSettings.eyeAdaptationArg
    let eyeTargetLuminanceArg = visualSettings.eyeTargetLuminanceArg
    let eyeWhiteMultipleArg = visualSettings.eyeWhiteMultipleArg
    let cameraPhotonNoiseEnabled = visualSettings.cameraPhotonNoiseEnabled
    let cameraPhotonParamsResolved = visualSettings.cameraPhotonParamsResolved
    let cameraDiffractionParamsResolved = visualSettings.cameraDiffractionParamsResolved
    let backgroundModeName = visualSettings.backgroundModeName
    let backgroundModeID = visualSettings.backgroundModeID
    let backgroundStarDensityArg = visualSettings.backgroundStarDensityArg
    let backgroundStarStrengthArg = visualSettings.backgroundStarStrengthArg
    let backgroundNebulaStrengthArg = visualSettings.backgroundNebulaStrengthArg
    let composeInnerEdgeArg = visualSettings.composeInnerEdgeArg
    let composeSpectralStepArg = visualSettings.composeSpectralStepArg
    let composeChunkArg = visualSettings.composeChunkArg
    let exposureSamplesArg = visualSettings.exposureSamplesArg
    let exposureArg = visualSettings.exposureArg
    let exposureModeName = visualSettings.exposureModeName
    let exposureModeID = visualSettings.exposureModeID
    let exposureEVArg = visualSettings.exposureEVArg
    let composePrecisionName = visualSettings.composePrecisionName
    let composePrecisionID = visualSettings.composePrecisionID
    let composeAnalysisMode = visualSettings.composeAnalysisMode
    if composeAnalysisMode == 75 && !(metricArg == 0 || spinArg == 0.0) {
        fail("--realism-debug schwarzschild-invariants requires --metric schwarzschild or exact Kerr --spin 0")
    }
    let composeCameraModelID = visualSettings.composeCameraModelID
    let composeCameraPsfSigmaArg = visualSettings.composeCameraPsfSigmaArg
    let composeCameraReadNoiseArg = visualSettings.composeCameraReadNoiseArg
    let composeCameraShotNoiseArg = visualSettings.composeCameraShotNoiseArg
    let composeCameraFlareStrengthArg = visualSettings.composeCameraFlareStrengthArg
    let autoExposureEnabled = visualSettings.autoExposureEnabled
    let composeExposureBase = visualSettings.composeExposureBase
    let spectralEncodingID = visualSettings.spectralEncodingID
    let composeExposure = visualSettings.composeExposure
    let presentationModeName = visualSettings.presentationModeName
    let presentationModeID = visualSettings.presentationModeID
    let preserveHighlightColor: UInt32 = (diskPhysicsModeID == 3 && visibleModeEnabled && composeAnalysisMode == 0) ? 1 : 0
    let useLinear32Intermediate = visualSettings.useLinear32Intermediate
    let diskModelResolution = ParamsBuilderPolicy.resolveDiskModel(
        diskModelArg: diskModelArg,
        diskPhysicsModeID: diskPhysicsModeID,
        visibleTeffModelID: visibleTeffModelID,
        diskAtlasPathArg: diskAtlasPathArg
    )
    let diskModelResolved = diskModelResolution.diskModelResolved
    let diskAtlasEnabled = diskModelResolution.diskAtlasEnabled
    let diskNoiseModel = diskModelResolution.diskNoiseModel
    let diskAtlasWrapPhi: UInt32 = 1
    if realismProfileID == 7 {
        let explicitlyNonNeutral: [(String, Double, Double)] = [
            ("--disk-orbital-boost", diskOrbitalBoostArg, 1.0),
            ("--disk-orbital-boost-inner", diskOrbitalBoostInnerArg, 1.0),
            ("--disk-orbital-boost-outer", diskOrbitalBoostOuterArg, 1.0),
            ("--disk-radial-drift", diskRadialDriftArg, 0.0),
            ("--disk-radial-drift-inner", diskRadialDriftInnerArg, 0.0),
            ("--disk-radial-drift-outer", diskRadialDriftOuterArg, 0.0),
            ("--disk-atlas-vr-scale", diskAtlasVrScaleArg, 0.0),
            ("--disk-atlas-vphi-scale", diskAtlasVphiScaleArg, 1.0),
        ]
        for (flag, value, expected) in explicitlyNonNeutral
        where cliArguments.contains(flag) && abs(value - expected) > 1.0e-12 {
            fail("\(flag) must be \(expected) for mri-shearing-box-data-v1; a local box supplies no global velocity phase")
        }
    }
    let resolvedDiskOrbitalBoostArg = realismProfileID == 7
        ? 1.0 : diskOrbitalBoostArg
    let resolvedDiskOrbitalBoostInnerArg = realismProfileID == 7
        ? 1.0 : diskOrbitalBoostInnerArg
    let resolvedDiskOrbitalBoostOuterArg = realismProfileID == 7
        ? 1.0 : diskOrbitalBoostOuterArg
    let resolvedDiskRadialDriftArg = realismProfileID == 7
        ? 0.0 : diskRadialDriftArg
    let resolvedDiskRadialDriftInnerArg = realismProfileID == 7
        ? 0.0 : diskRadialDriftInnerArg
    let resolvedDiskRadialDriftOuterArg = realismProfileID == 7
        ? 0.0 : diskRadialDriftOuterArg
    let resolvedDiskAtlasVrScaleArg = realismProfileID == 7
        ? 0.0 : diskAtlasVrScaleArg
    let resolvedDiskAtlasVphiScaleArg = realismProfileID == 7
        ? 1.0 : diskAtlasVphiScaleArg

    let diskAtlasResource = ParamsBuilderAssets.loadDiskAtlasResource(
        enabled: diskAtlasEnabled,
        path: diskAtlasPathArg,
        widthOverride: diskAtlasWidthArg,
        heightOverride: diskAtlasHeightArg,
        requireMRIContract: realismProfileID == 7
    )
    if !diskTimeSweepTimes.isEmpty && realismProfileID == 7 && !diskAtlasResource.isTimeMosaic {
        fail("--disk-time-sweep on the MRI route needs a local-realization-mosaic-time library in --disk-atlas", code: 2)
    }
    if diskAtlasResource.isMosaic && !diskAtlasStackPathArg.isEmpty {
        fail("an MRI mosaic atlas (\(ParamsBuilderAssets.mriMosaicContract)) cannot be combined with --disk-atlas-stack")
    }
    if let atlasSpin = diskAtlasResource.mosaicKerrSpin {
        // Kerr relativistic-local-box tile extents are spin dependent; a mosaic
        // built for another spin would place wrongly sized MRI tiles.
        let renderSpin = metricArg == 0 ? 0.0 : spinArg
        if abs(atlasSpin - renderSpin) > 1.0e-6 {
            fail(String(format: "MRI mosaic atlas was built for spin %.6f but the render uses spin %.6f; rebuild it with --kerr-spin", atlasSpin, renderSpin))
        }
    }
    let diskAtlasStack = ParamsBuilderAssets.loadDiskAtlasStack(
        path: diskAtlasStackPathArg,
        expectedWidth: diskAtlasResource.width,
        expectedHeight: diskAtlasResource.height
    )
    let diskAtlasData = ParamsBuilderAssets.interpolatedAtlasData(
        frames: diskAtlasStack.frames,
        times: diskAtlasStack.times,
        time: diskFlowTimeArg
    ) ?? diskAtlasResource.data
    let diskAtlasWidth = diskAtlasResource.width
    let diskAtlasHeight = diskAtlasResource.height
    let diskAtlasMetaRMin = diskAtlasResource.rNormMin
    let diskAtlasMetaRMax = diskAtlasResource.rNormMax
    let diskAtlasMetaRWarp = diskAtlasResource.rNormWarp
    let diskAtlasRMinDefault = 1.0
    let diskAtlasRMaxDefault = max(diskAtlasRMinDefault + 1e-6, rcp)
    let diskAtlasRMin = max(0.0, (diskAtlasRMinArg >= 0.0) ? diskAtlasRMinArg : (diskAtlasMetaRMin ?? diskAtlasRMinDefault))
    let diskAtlasRMaxCandidate = (diskAtlasRMaxArg >= 0.0) ? diskAtlasRMaxArg : (diskAtlasMetaRMax ?? diskAtlasRMaxDefault)
    let diskAtlasRMax = max(diskAtlasRMin + 1e-6, diskAtlasRMaxCandidate)
    let diskAtlasRWarpCandidate = (diskAtlasRWarpArg >= 0.0) ? diskAtlasRWarpArg : (diskAtlasMetaRWarp ?? 1.0)
    let diskAtlasRWarp = max(1e-3, diskAtlasRWarpCandidate)
    let diskVolumeAssembly = ParamsBuilderDiskVolume.resolve(
        diskPhysicsModeID: diskPhysicsModeID,
        thickCloudExplicit: thickCloudExplicit,
        diskVolumePathArg: diskVolumePathArg,
        diskVol0PathArg: diskVol0PathArg,
        diskVol1PathArg: diskVol1PathArg,
        diskMetaPathArg: diskMetaPathArg,
        diskVolumeTauScaleRawArg: diskVolumeTauScaleRawArg,
        diskVolumeROverrideArg: diskVolumeROverrideArg,
        diskVolumePhiOverrideArg: diskVolumePhiOverrideArg,
        diskVolumeZOverrideArg: diskVolumeZOverrideArg,
        rcp: rcp,
        visibleModeEnabled: visibleModeEnabled,
        photosphereRhoThresholdArg: photosphereRhoThresholdArg
    )
    let diskVolumeTauScaleArg = diskVolumeAssembly.diskVolumeTauScaleArg
    let diskVolumeFormatArg = diskVolumeAssembly.diskVolumeFormatArg
    let diskVolumeLegacyEnabled = diskVolumeAssembly.diskVolumeLegacyEnabled
    let diskVolumeGRMHDEnabled = diskVolumeAssembly.diskVolumeGRMHDEnabled
    let diskVolumeThickEnabled = diskVolumeAssembly.diskVolumeThickEnabled
    let diskVolumeEnabled = diskVolumeAssembly.diskVolumeEnabled
    let diskVolume0Data = diskVolumeAssembly.diskVolume0Data
    let diskVolume1Data = diskVolumeAssembly.diskVolume1Data
    let diskVolumeR = diskVolumeAssembly.diskVolumeR
    let diskVolumePhi = diskVolumeAssembly.diskVolumePhi
    let diskVolumeZ = diskVolumeAssembly.diskVolumeZ
    let diskVol0PathResolved = diskVolumeAssembly.diskVol0PathResolved
    let diskVol1PathResolved = diskVolumeAssembly.diskVol1PathResolved
    let diskVolumeRMin = diskVolumeAssembly.diskVolumeRMin
    let diskVolumeRMax = diskVolumeAssembly.diskVolumeRMax
    let diskVolumeRWarp = diskVolumeAssembly.diskVolumeRWarp
    // The spectral volume needs vertical room for the Gaussian atmosphere:
    // cover ~4 scale heights so the photosphere and thin corona both fit.
    // Spectral-volume vertical extent follows the hydrostatic scale height,
    // which the shader derives from mdot (H = 0.75 mdot rs asymptotically).
    // Cover ~4 H so the photosphere and thin corona fit, but no more - a
    // fixed-thick density box would let the optical-depth tail dominate and
    // make thickness insensitive to the matter supply. Floor keeps a thin
    // disk from collapsing below sampling resolution.
    let spectralVolumeHMaxNorm = 0.75 * diskMdotEddArg
    let diskVolumeZMax = diskSpectralVolumeEnabled
        ? max(0.12, 4.0 * spectralVolumeHMaxNorm)
        : diskVolumeAssembly.diskVolumeZMax
    // GRMHD volumes may use the existing packed radial-warp slot to avoid an
    // ABI expansion. Explicit --disk-atlas-r-warp still overrides metadata.
    let effectiveDiskAtlasRWarp = (diskVolumeGRMHDEnabled && diskAtlasRWarpArg < 0.0) ? diskVolumeRWarp : diskAtlasRWarp
    let photosphereRhoThresholdResolved = diskVolumeAssembly.photosphereRhoThresholdResolved

    if composeGPU {
        if (width % downsampleArg) != 0 || (height % downsampleArg) != 0 {
            FileHandle.standardError.write(Data("error: width/height must be divisible by --downsample\n".utf8))
            exit(2)
        }
    }

    let c: Double = 299_792_458
    let G: Double = 6.67430e-11
    let k: Double = 1.380649e-23
    // One authoritative black-hole mass drives spacetime length/time scales,
    // source thermodynamics, and shutter/worldline conversion.  Keeping a
    // fixed geometry mass while --bh-mass changed only the visible source made
    // dimensional spectra and time-dependent camera physics inconsistent.
    let M: Double = visibleBhMassArg

    let rsD = 2.0 * G * M / (c * c)
    let reD = rsD * rcp
    let heD = rsD * diskHFactor
    let grmhdPhysicalUnits = ParamsBuilderGRMHDUnits.resolve(
        enabled: diskVolumeGRMHDEnabled,
        metadataPath: diskMetaPathArg,
        vol0Path: diskVol0PathResolved,
        vol1Path: diskVol1PathResolved,
        vol0Data: diskVolume0Data,
        vol1Data: diskVolume1Data,
        r: diskVolumeR,
        phi: diskVolumePhi,
        z: diskVolumeZ,
        blackHoleMassKg: M,
        gravitationalRadiusM: 0.5 * rsD,
        rendererSpin: spinArg
    )
    if !grmhdUnitsReadbackPath.isEmpty && !grmhdPhysicalUnits.calibrated {
        fail("--grmhd-units-readback requires strictly calibrated physicalUnitsV1 metadata")
    }
    let grmhdPhysicalUnitsMetadataLabel = grmhdPhysicalUnits.metadataSHA256.isEmpty
        ? "none"
        : grmhdPhysicalUnits.metadataSHA256
    var grmhdCovariantTransfer = ParamsBuilderGRMHDUnits.resolveCovariantTransfer(
        requestedRaw: grmhdCovariantTransferRaw,
        diskPhysicsModeID: diskPhysicsModeID,
        diskVolumeFormatArg: diskVolumeFormatArg,
        metricArg: metricArg,
        spinArg: spinArg,
        physicalUnits: grmhdPhysicalUnits,
        diskGrmhdVelScaleArg: diskGrmhdVelScaleArg,
        diskGrmhdDensityScaleArg: diskGrmhdDensityScaleArg,
        diskGrmhdBScaleArg: diskGrmhdBScaleArg,
        diskGrmhdEmissionScaleArg: diskGrmhdEmissionScaleArg,
        diskGrmhdAbsorptionScaleArg: diskGrmhdAbsorptionScaleArg,
        grmhdTransportAlphaScaleArg: grmhdTransportAlphaScaleArg,
        diskGrmhdDebugID: diskGrmhdDebugID,
        diskPolarizedRTEnabled: diskPolarizedRTEnabled,
        visibleModeEnabled: visibleModeEnabled,
        photosphereRhoThresholdResolved: photosphereRhoThresholdResolved,
        rayBundleEnabled: rayBundleEnabled,
        rayBundleActive: rayBundleActive,
        grmhdBranchIsolationID: grmhdBranchIsolationID,
        grmhdSmoothWeightModeID: grmhdSmoothWeightModeID,
        grmhdSmoothEmissionScaleArg: grmhdSmoothEmissionScaleArg,
        grmhdCloudEmissionScaleArg: grmhdCloudEmissionScaleArg,
        diskAtlasEnabled: diskAtlasEnabled,
        diskPrecisionTextureArg: diskPrecisionTextureArg,
        diskPrecisionCloudsEnabled: diskPrecisionCloudsEnabled,
        diskCloudCoverageArg: diskCloudCoverageArg,
        diskCloudOpticalDepthArg: diskCloudOpticalDepthArg,
        diskCloudPorosityArg: diskCloudPorosityArg,
        diskCloudShadowStrengthArg: diskCloudShadowStrengthArg,
        backgroundModeID: backgroundModeID,
        backgroundStarDensityArg: backgroundStarDensityArg,
        backgroundStarStrengthArg: backgroundStarStrengthArg,
        backgroundNebulaStrengthArg: backgroundNebulaStrengthArg
    )
    // Physical shutter window in diskFlowTime units. The heating-field shear
    // uses phase = diskFlowTime * (r/rs)^-1.5, while the physical Keplerian
    // rate is dphi/dt = (c / (sqrt(2) rs)) * (r/rs)^-1.5, so one flow-time
    // unit equals sqrt(2)*rs/c seconds of coordinate time.
    let shutterFlowTimeSpan: Double = {
        guard motionBlurSamplesArg > 1 else { return 0.0 }
        let span = Double(visualSettings.cameraShutterSecondsArg)
            * motionBlurTimeLapseArg
            * c / (2.0.squareRoot() * rsD)
        return span.isFinite ? max(span, 0.0) : 0.0
    }()
    let visibleTeffR0Meters = visibleTeffR0RsArg * rsD
    let visibleRInMeters = visibleRInRsArg * rsD
    let diskInnerRadiusCompose = diskInnerRadiusM(metric: metricArg, spin: spinArg, rs: rsD)
    let diskHorizonRadiusCompose = diskHorizonRadiusM(metric: metricArg, spin: spinArg, rs: rsD) * (1.0 + 2.0e-5)
    let visiblePhysicalTeffExplicit = cliArguments.contains("--bh-mass") || cliArguments.contains("--mdot")
    let visibleTeffT0Resolved: Double = {
        guard diskPhysicsModeID == 3,
              visibleModeEnabled,
              visibleTeffModelID == 3,
              !cliArguments.contains("--teff-T0"),
              visiblePhysicalTeffExplicit else {
            return visibleTeffT0Arg
        }
        let visibleRs = 2.0 * G * visibleBhMassArg / (c * c)
        let rInNormForCalibration = (visibleRInRsArg > 0.0) ? visibleRInRsArg : (diskInnerRadiusCompose / max(rsD, 1e-30))
        return ParamsBuilderVisible.calibratedGRMHDHybridT0(
            blackHoleMass: visibleBhMassArg,
            mdot: visibleMdotArg,
            r0Meters: visibleTeffR0RsArg * visibleRs,
            rInMeters: rInNormForCalibration * visibleRs
        ) ?? visibleTeffT0Arg
    }()

    let camPos = SIMD3<Float>(Float(rsD * camXFactor), Float(rsD * camYFactor), Float(rsD * camZFactor))
    if diskPhysicsModeID == 0 && camPos.z == 0.0 {
        let observerCylindricalRadius = hypot(Double(camPos.x), Double(camPos.y))
        if observerCylindricalRadius > diskInnerRadiusCompose &&
            observerCylindricalRadius < reD {
            fail("the zero-thickness thin-surface observer lies on the emitting annulus; choose a nonzero --camZ or a finite-thickness source", code: 2)
        }
    }
    let z = normalize(camPos)

    let vup = abs(z.z) > 0.999 ? SIMD3<Float>(0, 1, 0) : SIMD3<Float>(0, 0, 1)
    let planeX0 = normalize(cross(vup, z))
    let planeY0 = normalize(cross(z, planeX0))
    let roll = Float(rollDeg * Double.pi / 180.0)
    let planeX = cos(roll) * planeX0 + sin(roll) * planeY0
    let planeY = normalize(cross(z, planeX))

    let d = Float(Double(width) / (2.0 * tan(fovDeg * Double.pi / 360.0)))
    let observerResolution = ObserverStateFactory.build(
        metricName: metricName,
        spin: spinArg,
        massKg: M,
        rsMeters: rsD,
        camPosMeters: camPos,
        rollDegrees: rollDeg
    )
    let observerInsideKerrStationaryLimit: Bool = {
        let packedSpin = Double(observerResolution.state.scales.y)
        guard metricName == "kerr", packedSpin != 0.0 else { return false }
        let r = Double(observerResolution.state.eventBL.y)
        let theta = Double(observerResolution.state.eventBL.z)
        let cosTheta = cos(theta)
        let sigma = r * r + packedSpin * packedSpin * cosTheta * cosTheta
        guard sigma.isFinite, sigma > 0.0 else { return false }
        let gtt = -(1.0 - 2.0 * r / sigma)
        return gtt >= 0.0
    }()
    let observerWorldlineResolution = ObserverWorldlineFactory.build(
        metricName: metricName,
        spin: spinArg,
        massKg: M,
        rsMeters: rsD,
        camPosMeters: camPos,
        rollDegrees: rollDeg,
        imageHeight: height
    )
    // Explicit one-shot validation corpus. It neither consumes nor mutates
    // the requested render camera and is rejected if any V1 worldline option
    // is present.
    let ksObserverWorldlineDiagnosticResolution =
        KSTimelikeWorldlineDiagnosticFactory.build()
    let observerShutterDurationSeconds = observerWorldlineResolution.map {
        $0.tauCloseSeconds - $0.tauOpenSeconds
    } ?? 0.0
    let observerAcquisitionSpanSeconds = observerWorldlineResolution.map {
        $0.acquisitionEndSeconds - $0.tauOpenSeconds
    } ?? 0.0
    let observerSlowLightReadbackBytes: Int = {
        guard let worldline = observerWorldlineResolution,
              !worldline.slowLightReadbackPath.isEmpty else {
            return 0
        }
        let (pixels, pixelOverflow) = width.multipliedReportingOverflow(
            by: height
        )
        let (rays, rayOverflow) = pixels.multipliedReportingOverflow(
            by: worldline.samplesPerRow
        )
        let (bytes, byteOverflow) = rays.multipliedReportingOverflow(
            by: MemoryLayout<ObserverSlowLightRayRecordV1>.stride
        )
        guard !pixelOverflow, !rayOverflow, !byteOverflow,
              rays > 0, bytes > 0, bytes <= 256 * 1024 * 1024 else {
            fail("--observer-slow-light-readback exceeds the 256 MiB validation-only bound", code: 2)
        }
        return bytes
    }()
    grmhdCovariantTransfer = ParamsBuilderGRMHDUnits
        .restrictCovariantTransferToInstantaneousObserver(
            grmhdCovariantTransfer,
            runtimeNativePrimitiveSampling:
                grmhdPhysicalUnits.runtimeNativePrimitiveSampling,
            observerWorldlinePresent: observerWorldlineResolution != nil,
            observerShutterMode:
                observerWorldlineResolution?.shutterName ?? "instantaneous",
            observerShutterDurationSeconds: observerShutterDurationSeconds,
            observerAcquisitionSpanSeconds: observerAcquisitionSpanSeconds,
            observerRowDelaySeconds:
                observerWorldlineResolution?.rowDelaySeconds ?? 0.0,
            motionBlurSamples: motionBlurSamplesArg,
            shutterFlowTimeSpan: shutterFlowTimeSpan
        )

    // The Kerr geodesic now carries signed q_t and q_phi in the regular
    // observer-frequency gauge.  Mode-3 volumetric GRMHD transfer is a
    // separate limitation in the legacy lane: its Schwarzschild-style
    // Doppler/gravity proxy is not a covariant photon-fluid contraction for
    // q_t<=0 rays. RT-COV-1b may cross the stationary limit only after both
    // the strict source/unit/vector/scalar gate and the instantaneous-observer
    // gate select FC6. Permit the launch-only diagnostic (it returns before
    // source transfer), but fail closed for any image that would consume the
    // legacy proxy.
    if diskVolumeGRMHDEnabled && !grmhdCovariantTransfer.enabled &&
        observerInsideKerrStationaryLimit &&
        !cliArguments.contains("--observer-ray-diagnostics") {
        fail(
            "Kerr geodesics support this ergoregion observer, but the current GRMHD "
            + "volumetric transfer is not a covariant signed-q_t photon-fluid law; "
            + "move the observer outside the stationary-limit surface or use a "
            + "validated thin/thick surface source",
            code: 2
        )
    }
    if observerWorldlineResolution != nil {
        let slowLightRequested =
            observerWorldlineResolution?.sourceTimingName == "slow-light"
        let (pixelCount, pixelOverflow) = width.multipliedReportingOverflow(by: height)
        let (shutterRayCount, rayOverflow) = pixelCount.multipliedReportingOverflow(
            by: observerWorldlineResolution?.samplesPerRow ?? 1
        )
        if pixelOverflow || rayOverflow || shutterRayCount <= 0 ||
            UInt64(shutterRayCount) > UInt64(UInt32.max) {
            fail("--observer-worldline image x shutter sample count exceeds the UInt32 terminal-ledger bound", code: 2)
        }
        if diskPhysicsModeID != 0 {
            fail("--observer-worldline v1 is currently validated only for the thin surface source (disk physics mode 0)", code: 2)
        }
        if slowLightRequested && diskAtlasEnabled {
            fail("--observer-source-timing slow-light admits only the analytic Page-Thorne thin surface; disk atlases are outside OBS-SLOWLIGHT-TIME-1", code: 2)
        }
        if slowLightRequested && visibleTeffModelID != 2 {
            fail("--observer-source-timing slow-light requires --teff-model nt; parametric, thin-disk, slim, and GRMHD-hybrid temperature closures are outside OBS-SLOWLIGHT-TIME-1", code: 2)
        }
        if slowLightRequested && diskReturningRadArg != 0.0 {
            fail("--observer-source-timing slow-light rejects returning radiation until its retarded multi-bounce timing is defined", code: 2)
        }
        if let worldline = observerWorldlineResolution {
            // Worldline diagnostics and renderer products are written at
            // different phases. Prove that no diagnostic can overwrite the
            // image, collision stream, or one of their metadata sidecars
            // before any renderer writer runs. Only artifacts active in the
            // direct worldline path participate in this proof.
            var rendererArtifactPaths: [(owner: String, path: String)] = [
                ("renderer collision output", outPath),
                ("renderer collision metadata", outPath + ".json"),
                ("renderer image output", imageOutPath),
                ("renderer exposure diagnostics", imageOutPath + ".exposure_debug.json"),
            ]
            if discardCollisionOutput {
                rendererArtifactPaths.removeAll {
                    $0.owner == "renderer collision output"
                }
            }
            var diagnosticArtifactPaths: [(owner: String, path: String)] = []
            if !worldline.readbackPath.isEmpty {
                diagnosticArtifactPaths.append((
                    "--observer-worldline-readback",
                    worldline.readbackPath
                ))
            }
            if !worldline.radianceOutPath.isEmpty {
                diagnosticArtifactPaths.append((
                    "--observer-worldline-radiance-out",
                    worldline.radianceOutPath
                ))
            }
            if !worldline.slowLightReadbackPath.isEmpty {
                diagnosticArtifactPaths.append((
                    "--observer-slow-light-readback",
                    worldline.slowLightReadbackPath
                ))
                diagnosticArtifactPaths.append((
                    "--observer-slow-light-readback sidecar",
                    worldline.slowLightReadbackPath + ".json"
                ))
            }
            func fileSystemObjectIdentity(
                _ attributes: [FileAttributeKey: Any]
            ) -> String? {
                guard let system = attributes[.systemNumber] as? NSNumber,
                      let file = attributes[.systemFileNumber]
                        as? NSNumber else {
                    return nil
                }
                return "\(system.uint64Value):\(file.uint64Value)"
            }
            func validateExistingArtifactEntry(
                owner: String, path: String
            ) -> [String] {
                do {
                    let attributes = try FileManager.default
                        .attributesOfItem(atPath: path)
                    guard let type = attributes[.type]
                            as? FileAttributeType,
                          type == .typeRegular else {
                        fail(
                            "worldline renderer and diagnostic artifacts must be regular files when they already exist; symbolic links and special files are rejected for \(owner) at \(path)",
                            code: 2
                        )
                    }
                    var identities = [String]()
                    if let identity = fileSystemObjectIdentity(attributes) {
                        identities.append(identity)
                    }
                    return identities
                } catch let error as NSError {
                    if error.domain == NSCocoaErrorDomain
                        && (
                            error.code == NSFileNoSuchFileError
                            || error.code == NSFileReadNoSuchFileError
                        ) {
                        return []
                    }
                    fail(
                        "could not safely inspect \(owner) artifact path \(path): \(error.localizedDescription)",
                        code: 2
                    )
                }
            }
            var artifactOwnerByPath = [String: String]()
            var artifactOwnerByFileIdentity = [String: String]()
            for artifact in rendererArtifactPaths + diagnosticArtifactPaths {
                if ObserverArtifactPathIdentity.containsParentTraversal(
                    artifact.path
                ) {
                    fail(
                        "worldline renderer and diagnostic artifact paths may not contain a '..' component",
                        code: 2
                    )
                }
                let fileIdentities = validateExistingArtifactEntry(
                    owner: artifact.owner, path: artifact.path
                )
                for fileIdentity in fileIdentities {
                    if let existing = artifactOwnerByFileIdentity[
                        fileIdentity
                    ] {
                        fail(
                            "worldline renderer and diagnostic artifacts must not be hard links to the same existing filesystem object; \(existing) and \(artifact.owner) share object \(fileIdentity)",
                            code: 2
                        )
                    }
                    artifactOwnerByFileIdentity[fileIdentity] =
                        artifact.owner
                }
                let identity = ObserverArtifactPathIdentity.comparisonKey(
                    artifact.path
                )
                if let existing = artifactOwnerByPath[identity] {
                    fail(
                        "diagnostic output paths must be distinct from renderer output paths and all active renderer artifacts must be distinct; "
                        + "\(existing) and \(artifact.owner) alias "
                        + identity,
                        code: 2
                    )
                }
                artifactOwnerByPath[identity] = artifact.owner
            }
        }
        if cliArguments.contains("--observer-ray-diagnostics") {
            fail("--observer-ray-diagnostics is single-event only; use --observer-worldline-readback for a worldline", code: 2)
        }
        if rayBundleActive { fail("--observer-worldline does not yet support the ray-bundle path", code: 2) }
        if taaSamplesArg != 1 { fail("--observer-worldline owns physical shutter sampling; --taa-samples must remain 1", code: 2) }
        if composeAnalysisMode != 0 { fail("--observer-worldline v1 requires the linear-radiance compose path (analysis mode off)", code: 2) }
        if visibleModeEnabled { fail("--observer-worldline v1 is not yet validated for the visible collision-field path", code: 2) }
        if linear32Intermediate || !composeHDRInputPath.isEmpty {
            fail("--observer-worldline v1 requires direct HDR tracing and cannot use an HDR file intermediate", code: 2)
        }
        if realismProfileID != 1 {
            fail("--observer-worldline v1 requires --realism-profile physical so the shutter retraces one frozen, observer-independent source", code: 2)
        }
        if diskPrecisionCloudsEnabled || diskCloudCoverageArg > 0.0 ||
            diskCloudOpticalDepthArg > 0.0 || diskCloudPorosityArg > 0.0 ||
            diskCloudShadowStrengthArg > 0.0 {
            fail("--observer-worldline v1 rejects precision-cloud source transfer because it still consumes per-ray rec.ct", code: 2)
        }
        if motionBlurSamplesArg != 1 {
            fail("--observer-worldline owns shutter quadrature; nested --motion-blur-samples must remain 1", code: 2)
        }
        if backgroundModeID != 0 {
            fail("--observer-worldline v1 requires --background off until the transported observer tetrad is also carried into a physical celestial-sky model", code: 2)
        }
        if let worldline = observerWorldlineResolution,
           presentationModeID == 3 || presentationModeID == 4 || presentationModeID == 5 {
            let observerDuration = worldline.tauCloseSeconds - worldline.tauOpenSeconds
            let sensorDuration = Double(visualSettings.cameraShutterSecondsArg)
            // Camera settings are packed through binary32; accept only the
            // corresponding representation error, not a physically different
            // exposure duration.
            let durationScale = max(max(abs(observerDuration), abs(sensorDuration)), 1.0e-6)
            if abs(observerDuration - sensorDuration) > 4.0e-7 * durationScale {
                fail("camera/cinematic output requires --observer-shutter-proper-seconds to equal the camera shutter (\(sensorDuration) s); the current observer duration is \(observerDuration) s", code: 2)
            }
        }
    }

    // auto: the Kerr-Schild chart is the production default for Kerr
    // razor-thin surface renders.  Boyer-Lindquist is kept where its own
    // evidence is bound: paper-grade admission (the packed-params claim vector
    // and ledgers were recorded on the BL route), observer worldlines (their
    // per-row event schedule has only been validated on BL), the source-free
    // KS candidate lane, and every non-thin or volume source.
    let scienceAdmissionRequested =
        cliArguments.contains("--science-certification") ||
        cliArguments.contains("--print-science-admission-candidate")
    let kerrChartMode: UInt32 = kerrChartRequested ?? (
        (metricName == "kerr" && diskPhysicsModeID == 0 &&
         !diskVolumeEnabled && !diskSpectralVolumeEnabled &&
         !ksPrimaryCandidateEnabled && !scienceAdmissionRequested &&
         observerWorldlineResolution == nil &&
         ksObserverWorldlineDiagnosticResolution == nil) ? 1 : 0
    )
    if kerrChartRequested == 1 && scienceAdmissionRequested {
        fail(
            "--kerr-chart ks has no paper-grade admission evidence yet; "
            + "use --kerr-chart bl (or omit it) with --science-certification",
            code: 2
        )
    }
    if kerrChartMode == 1 {
        if observerWorldlineResolution != nil ||
            ksObserverWorldlineDiagnosticResolution != nil {
            fail(
                "--kerr-chart ks is not validated with observer worldlines; "
                + "use --kerr-chart bl",
                code: 2
            )
        }
        if ksPrimaryCandidateEnabled {
            fail(
                "--kerr-chart ks and --geodesic-integrator cartesian-ks-candidate "
                + "are separate lanes; choose one",
                code: 2
            )
        }
        if metricName != "kerr" {
            fail("--kerr-chart ks requires --metric kerr", code: 2)
        }
        if diskPhysicsModeID != 0 || diskVolumeEnabled ||
            diskSpectralVolumeEnabled {
            fail(
                "--kerr-chart ks currently supports only the razor-thin "
                + "surface source (disk physics mode 0, no volume transport)",
                code: 2
            )
        }
    }

    // KS-VOL-4: mri-eddy-volume-v1 (docs/realism/kerr_ks_volume_clouds_v1.md).
    // The KS tracer integrates transfer through the |z| <= 4H slab instead of
    // the z = 0 crossing.  Selected by --disk-volume-ks-v1 1 (run_pipeline.sh
    // --source-model mri-eddy-volume-v1); packed into the reserved
    // pcdSourceC.z (kappa_c) and .w (tau0 * w: the vertical optical depth
    // tau0 of the smooth layer times the clump column normalisation w; the
    // kernel uses only that product), so the Params ABI is unchanged and
    // kappa_c = 0 keeps the thin route bit-identical.  tau0 is read raw:
    // the disk policy keeps zeroing diskCloudOpticalDepth (no procedural or
    // precision cloud is active on this route).
    let ksVolumeEnabled = intArg("--disk-volume-ks-v1", default: 0) != 0
    if mriEddyPhysicsVersion == 2 && realismProfileID != 8 {
        fail("--mri-eddy-physics v2 applies only to --realism-profile mri-eddy-thin-disk-v1 (and its KS volume)", code: 2)
    }
    let ksVolumeAspectArg = doubleArg("--disk-cloud-aspect", default: 1.5)
    var ksVolumeColumnNorm = 1.0
    // EXPERIMENTAL (exp/mri-eddy-calibrated-v2): --disk-cloud-relief s is the
    // sigma of ln rho in the layers above 2H (mean-preserving log-normal in
    // the MRI field; Blaes, Hirose & Krolik 2007 report factor ~10 density
    // fluctuations there, no holes).  0 = off.  Exclusive with porosity,
    // which cuts holes instead.
    let ksVolumeReliefArg = doubleArg("--disk-cloud-relief", default: 0.0)
    // EXPERIMENTAL: --disk-cloud-detail L adds the turbulence below the basis
    // limit (k = 80 per radian) down to L scale heights, changing with height:
    // full density relief, and heating with sd 0.15 below the photospheric
    // filter (2 H).  Relief then follows the scattering depth.  0 = off.
    let ksVolumeDetailArg = doubleArg("--disk-cloud-detail", default: 0.0)
    if cliArguments.contains("--disk-cloud-detail") {
        if !(ksVolumeDetailArg == 0.0 || (0.1...2.0).contains(ksVolumeDetailArg)) {
            fail("--disk-cloud-detail must be 0 (off) or in [0.1, 2] scale heights", code: 2)
        }
        if ksVolumeDetailArg > 0.0 && (!ksVolumeEnabled || !(ksVolumeReliefArg > 1e-4)) {
            fail("--disk-cloud-detail needs the KS volume with --disk-cloud-relief", code: 2)
        }
    }
    // EXPERIMENTAL: --disk-detail-filter 1 averages the --disk-cloud-detail
    // waves over the pixel before the light is computed (like a mipmap), so one
    // ray per pixel does not flicker.  Mean light is corrected.  0 = off.
    let ksVolumeDetailFilterArg = intArg("--disk-detail-filter", default: 0)
    if cliArguments.contains("--disk-detail-filter") {
        if ksVolumeDetailFilterArg != 0 && ksVolumeDetailFilterArg != 1 {
            fail("--disk-detail-filter must be 0 (off) or 1 (on)", code: 2)
        }
        if ksVolumeDetailFilterArg == 1 && !(ksVolumeDetailArg > 0.0) {
            fail("--disk-detail-filter 1 needs --disk-cloud-detail", code: 2)
        }
    }
    // EXPERIMENTAL: --disk-box-light FILE lays the surface light of a
    // radiation-pressure shearing box over the smooth layer, instead of the
    // wave patterns.  --disk-box-large-waves 1 adds waves above the size
    // of that box at the strength measured in a wider one, 2 also ASSUMED
    // waves above the wider one.
    let boxLightPathArg = stringArg("--disk-box-light", default: "")
    let boxLargeWavesArg = intArg("--disk-box-large-waves", default: 0)
    // EXPERIMENTAL: disk-wide rings of temperature, taken from quasar light
    // curves (Stone & Shen, arXiv 2210.07452: +-10 %, 0.5 dex in radius).
    let ringWavesArg = doubleArg("--disk-ring-waves", default: 0)
    let ringSeedArg = intArg("--disk-ring-seed", default: 0)
    if ringWavesArg != 0 && (!(0...0.3).contains(ringWavesArg) || boxLightPathArg.isEmpty) {
        fail("--disk-ring-waves must be 0 to 0.3 and needs --disk-box-light", code: 2)
    }
    if ringSeedArg != 0 && (!(0...1000).contains(ringSeedArg) || ringWavesArg == 0) {
        fail("--disk-ring-seed must be 0 to 1000 and needs --disk-ring-waves", code: 2)
    }
    // EXPERIMENTAL: strength of the pattern measured in a second box at 80 M.
    let boxOuterStrengthArg = intArg("--disk-box-outer-strength", default: 0)
    if boxOuterStrengthArg != 0 && (boxOuterStrengthArg != 1 || boxLightPathArg.isEmpty) {
        fail("--disk-box-outer-strength must be 0 or 1 and needs --disk-box-light", code: 2)
    }
    var boxLight: BoxLightV1? = nil
    if boxLargeWavesArg != 0 && (!(1...2).contains(boxLargeWavesArg) || boxLightPathArg.isEmpty) {
        fail("--disk-box-large-waves must be 0, 1 or 2 and needs --disk-box-light", code: 2)
    }
    if !boxLightPathArg.isEmpty {
        if !ksVolumeEnabled || mriEddyPhysicsVersion != 2 {
            fail("--disk-box-light needs --source-model mri-eddy-volume-v1 with --mri-eddy-physics v2", code: 2)
        }
        if ksVolumeDetailArg > 0.0 || diskCloudPorosityArg > 1e-4 {
            fail("--disk-box-light replaces the wave patterns; set --disk-cloud-detail 0 and --disk-cloud-porosity 0", code: 2)
        }
        do {
            boxLight = try BoxLightV1.load(path: boxLightPathArg, largeWaves: boxLargeWavesArg)
            boxLight?.ringWaves = ringWavesArg
            boxLight?.ringSeed = ringSeedArg
            boxLight?.outerStrength = boxOuterStrengthArg == 1
        } catch {
            fail(error.localizedDescription, code: 2)
        }
    }
    let ksVolumeTau0 = doubleArg("--disk-cloud-optical-depth", default: 0.0)
    if ksVolumeEnabled {
        if realismProfileID != 8 {
            fail("mri-eddy-volume-v1 requires --realism-profile mri-eddy-thin-disk-v1 (the shared dissipation field)", code: 2)
        }
        if kerrChartMode != 1 {
            fail("mri-eddy-volume-v1 runs only on the Kerr-Schild chart; use --metric kerr --kerr-chart ks", code: 2)
        }
        if !(abs(spinArg) > 1.0e-6) {
            fail("mri-eddy-volume-v1 is refused at a = 0 (planar route); use a nonzero --spin", code: 2)
        }
        if scienceAdmissionRequested || cliArguments.contains("--paper-grade") {
            fail("mri-eddy-volume-v1 has no paper-grade admission; drop --science-certification/--paper-grade", code: 2)
        }
        if !diskTimeSweepTimes.isEmpty {
            // The medium is time-dependent: every sweep frame is traced
            // (docs/realism/27: path cache over batches of frames).
            if mriEddyPhysicsVersion == 3 {
                fail("the volume --disk-time-sweep (path cache) covers mri-eddy physics v1/v2, not the radiation table", code: 2)
            }
            if metricArg == 0 || kerrChartMode != 1 {
                fail("the volume --disk-time-sweep needs --metric kerr --kerr-chart ks", code: 2)
            }
        }
        if !(ksVolumeAspectArg > 0.0) || !ksVolumeAspectArg.isFinite || ksVolumeAspectArg > 10.0 {
            fail("--disk-cloud-aspect must be in (0, 10]", code: 2)
        }
        if mriEddyPhysicsVersion != 3 && (!(ksVolumeTau0 > 0.0) || !(ksVolumeTau0 <= 1.0e5)) {
            fail("mri-eddy-volume-v1 needs --disk-cloud-optical-depth in (0, 1e5] (vertical tau0 of the smooth layer)", code: 2)
        }
        if mriEddyPhysicsVersion == 3 &&
            (diskCloudPorosityArg > 1e-4 || ksVolumeReliefArg > 1e-4 || diskTurbulenceArg > 1e-4) {
            fail("--disk-radiation-table: the medium is the table; set --disk-cloud-porosity 0 --disk-turbulence 0 and drop --disk-cloud-relief", code: 2)
        }
        ksVolumeColumnNorm = ksVolumeColumnNormV1(
            porosity: min(max(diskCloudPorosityArg, 0.0), 0.95),
            sigma: min(max(diskTurbulenceArg, 0.0), 1.5),
            aspect: ksVolumeAspectArg)
        if !(ksVolumeReliefArg >= 0.0) || !(ksVolumeReliefArg <= 2.0) {
            fail("--disk-cloud-relief must be in [0, 2] (sigma of ln rho above 2H)", code: 2)
        }
        if ksVolumeReliefArg > 1e-4 && mriEddyPhysicsVersion != 2 {
            fail("--disk-cloud-relief needs --mri-eddy-physics v2", code: 2)
        }
        if ksVolumeReliefArg > 1e-4 && diskCloudPorosityArg > 1e-4 {
            fail("--disk-cloud-relief and --disk-cloud-porosity are exclusive (relief has no holes); set --disk-cloud-porosity 0", code: 2)
        }
    } else if cliArguments.contains("--disk-cloud-relief") {
        fail("--disk-cloud-relief applies only to --source-model mri-eddy-volume-v1", code: 2)
    } else if cliArguments.contains("--disk-cloud-aspect") {
        fail("--disk-cloud-aspect applies only to --source-model mri-eddy-volume-v1", code: 2)
    }
    var radiationTable: RadiationTableV1? = nil
    if mriEddyPhysicsVersion == 3 {
        if !ksVolumeEnabled {
            fail("--disk-radiation-table needs the KS volume route (--source-model mri-eddy-volume-v1 / --disk-volume-ks-v1 1)", code: 2)
        }
        if diskAtlasEnabled || !diskAtlasStackPathArg.isEmpty {
            fail("--disk-radiation-table uploads the table as the atlas texture; drop --disk-atlas/--disk-atlas-stack", code: 2)
        }
        do {
            radiationTable = try RadiationTableV1.load(path: radiationTablePathArg,
                                                       scattering: radiationScatteringMode)
        } catch {
            fail(error.localizedDescription, code: 2)
        }
        if let meta = radiationTable?.meta {
            // a = 0 routes through the planar tracer, so a spin-0 table is
            // traced at a small nonzero spin (recorded in the ledger).
            if abs(spinArg - meta.spin) > 2.0e-3 {
                fail(String(format: "--disk-radiation-table: table spin %.4f, --spin %.4f (allowed difference 0.002)", meta.spin, spinArg), code: 2)
            }
            let rOutM = 2.0 * rcp
            if rOutM < exp(meta.lnRMax) {
                fail(String(format: "--disk-radiation-table reaches r = %.1f M; set --rcp >= %.1f so rays leave the table before escaping", exp(meta.lnRMax), 0.5 * exp(meta.lnRMax)), code: 2)
            }
        }
    }

    // Thin-disk visible limb law (docs/realism/thin_limb_grey_eddington_mono_v1.md).
    // bolometric-linear-v1 (default) applies the grey atmosphere's bolometric
    // 0.5 + 0.75 mu at every wavelength; grey-eddington-mono-v1 integrates
    // B_lambda(T(tau)) e^{-tau/mu} with 6-node Gauss-Laguerre (same
    // bolometric flux).  Packed into the former Params padding slot.
    let thinLimbLawRaw = stringArg("--thin-limb-law", default: "bolometric-linear-v1").lowercased()
    let thinLimbLawMode: UInt32
    switch thinLimbLawRaw {
    case "bolometric-linear-v1": thinLimbLawMode = 0
    case "grey-eddington-mono-v1": thinLimbLawMode = 1
    default:
        fail("--thin-limb-law must be bolometric-linear-v1 or grey-eddington-mono-v1", code: 2)
    }
    if thinLimbLawMode != 0 {
        if diskPhysicsModeID == 2 {
            fail("--thin-limb-law grey-eddington-mono-v1 applies to disk physics modes 0/1 only", code: 2)
        }
        if scienceAdmissionRequested || cliArguments.contains("--paper-grade") {
            fail("--thin-limb-law grey-eddington-mono-v1 has no paper-grade admission yet; drop --science-certification/--paper-grade", code: 2)
        }
    }

    // KS-GEO-PROD-CAND-1 is intentionally narrower than a source render.  It
    // exercises the actual per-pixel renderer dispatch, observer launch, DP5
    // integration and horizon/escape ledger in the past-horizon-regular
    // outgoing Cartesian KS chart,
    // but it is not yet allowed to manufacture a disk hit or radiance.  Keep
    // every source/interpreter ambiguity out of this admission lane.
    if ksPrimaryCandidateEnabled {
#if PREVIEW_FAST_MATH
        fail(
            "cartesian-ks-candidate requires the safe-precise Release Metal "
            + "math mode; PreviewRelease fast math is not admitted",
            code: 2
        )
#endif
        if !(1...16_384).contains(width) ||
            !(1...16_384).contains(height) {
            fail(
                "cartesian-ks-candidate requires width and height in 1...16384 "
                + "for the bounded UInt32 event-audit counter contract",
                code: 2
            )
        }
        let (_, candidatePixelCountOverflow) =
            width.multipliedReportingOverflow(by: height)
        if candidatePixelCountOverflow {
            fail(
                "cartesian-ks-candidate width*height overflowed the host Int",
                code: 2
            )
        }
        if metricName != "kerr" {
            fail(
                "--geodesic-integrator cartesian-ks-candidate requires --metric kerr",
                code: 2
            )
        }
        if composeAnalysisMode != 73 && composeAnalysisMode != 74 {
            fail(
                "cartesian-ks-candidate is source-free and requires "
                + "--realism-debug ray-terminal or ray-terminal-diagnostics",
                code: 2
            )
        }
        if presentationModeID != 1 || realismProfileID != 1 {
            fail(
                "cartesian-ks-candidate requires --presentation-mode scientific "
                + "and --realism-profile physical",
                code: 2
            )
        }
        if diskPhysicsModeID != 0 || visibleModeEnabled ||
            diskAtlasEnabled || diskVolumeEnabled ||
            diskReturningRadArg != 0.0 {
            fail(
                "cartesian-ks-candidate admits no disk atlas, volume, returning "
                + "radiation, or visible source; it validates only vacuum terminals",
                code: 2
            )
        }
        if observerWorldlineResolution != nil ||
            ksObserverWorldlineDiagnosticResolution != nil {
            fail(
                "cartesian-ks-candidate currently admits one exterior observation "
                + "event only; observer worldlines remain a separate gate",
                code: 2
            )
        }
        if observerResolution.resolvedName != "static" {
            fail(
                "cartesian-ks-candidate currently requires "
                + "--observer-frame static; moving/ZAMO observer frames "
                + "remain a separate validation gate",
                code: 2
            )
        }
        if (observerResolution.state.header.w &
            ObserverStateFlags.exactAxisLimitPatch) != 0 {
            fail(
                "cartesian-ks-candidate currently rejects the BL exact-axis adapter; "
                + "move the camera off-axis",
                code: 2
            )
        }
        if rayBundleActive || taaSamplesArg != 1 ||
            motionBlurSamplesArg != 1 {
            fail(
                "cartesian-ks-candidate requires one pinhole ray per pixel "
                + "(ray bundle, TAA, and motion blur off)",
                code: 2
            )
        }
        if backgroundModeID != 0 || !composeHDRInputPath.isEmpty {
            fail(
                "cartesian-ks-candidate requires --background off and cannot "
                + "consume an external HDR intermediate",
                code: 2
            )
        }
        if discardCollisionOutput {
            fail(
                "cartesian-ks-candidate requires --debug so CollisionInfo64 "
                + "terminal and invariant evidence is retained",
                code: 2
            )
        }
        if kerrTolArg > 1.0e-6 {
            fail(
                "cartesian-ks-candidate requires --kerr-tol 1e-6; the "
                + "near-extremal signed-spin corpus does not close at 1e-5",
                code: 2
            )
        }
        if cliArguments.contains("--observer-ray-diagnostics") ||
            cliArguments.contains("--serve") {
            fail(
                "cartesian-ks-candidate cannot be combined with observer-ray "
                + "diagnostics or the preview server",
                code: 2
            )
        }
    }

                var config = ResolvedRenderConfig()
        config.width = width
        config.height = height
        config.preset = preset
        config.outPath = outPath
        config.linear32OutPath = linear32OutPath
        config.composeHDRInputPath = composeHDRInputPath
        config.composeExternalHDRInput = !composeHDRInputPath.isEmpty
        config.imageOutPath = imageOutPath
        config.composeGPU = composeGPU
        config.gpuFullCompose = gpuFullCompose
        config.discardCollisionOutput = discardCollisionOutput
        config.linear32IntermediateRequested = linear32Intermediate
        config.traceHDRDirectMode = observerWorldlineResolution == nil ? traceHDRDirectMode : "on"
        config.downsampleArg = downsampleArg
        config.metricName = metricName
        config.metricArg = metricArg
        config.geodesicIntegratorName = geodesicIntegratorName
        config.ksPrimaryCandidateEnabled = ksPrimaryCandidateEnabled
        config.kerrChartMode = kerrChartMode
        config.ksVolumeAspect = ksVolumeEnabled ? ksVolumeAspectArg : 0.0
        config.ksVolumeColumnNorm = ksVolumeEnabled ? ksVolumeTau0 * ksVolumeColumnNorm : 1.0
        config.ksVolumeTau0 = ksVolumeEnabled ? ksVolumeTau0 : 0.0
        config.ksVolumeRelief = ksVolumeEnabled ? ksVolumeReliefArg : 0.0
        config.ksVolumeDetail = ksVolumeDetailArg
        config.boxLight = boxLight
        config.ksVolumeDetailFilter = ksVolumeDetailFilterArg == 1 || boxLight != nil ? 0.29 : 0.0   // rms radius of a square pixel
        config.mriEddyPhysicsVersion = mriEddyPhysicsVersion
        config.thinLimbLawMode = thinLimbLawMode
        config.spectralEncoding = spectralEncoding
        config.spectralEncodingID = spectralEncodingID
        config.diskPhysicsModeID = diskPhysicsModeID
        config.diskPhysicsModeArg = diskPhysicsModeArg
        config.diskModelResolved = diskModelResolved
        config.diskNoiseModel = diskNoiseModel
        config.diskAtlasEnabled = diskAtlasEnabled
        config.diskAtlasPathArg = diskAtlasEnabled ? diskAtlasPathArg : ""
        config.diskAtlasWidth = diskAtlasWidth
        config.diskAtlasHeight = diskAtlasHeight
        config.diskAtlasWrapPhi = diskAtlasWrapPhi
        config.diskAtlasMosaic = diskAtlasEnabled && diskAtlasResource.isMosaic
        config.diskAtlasTimeMosaic = diskAtlasEnabled && diskAtlasResource.isTimeMosaic
        config.diskAtlasTempScaleArg = diskAtlasTempScaleArg
        config.diskAtlasDensityBlendArg = diskAtlasDensityBlendArg
        config.diskAtlasVrScaleArg = resolvedDiskAtlasVrScaleArg
        config.diskAtlasVphiScaleArg = resolvedDiskAtlasVphiScaleArg
        config.diskAtlasRMin = diskAtlasRMin
        config.diskAtlasRMax = diskAtlasRMax
        config.diskAtlasRWarp = effectiveDiskAtlasRWarp
        config.diskAtlasData = diskAtlasData
        config.diskAtlasStackFrames = diskAtlasStack.frames
        config.diskAtlasStackTimes = diskAtlasStack.times
        if let radiationTable {
            // The KS volume route samples the table through the atlas
            // texture slot; diskAtlasMode stays 0 (atlas source off).
            config.diskAtlasWidth = radiationTable.width
            config.diskAtlasHeight = radiationTable.height
            config.diskAtlasData = radiationTable.atlasData
            config.radiationTablePath = radiationTablePathArg
            config.radiationTableScattering = radiationScatteringMode
            config.radiationTableMeta = radiationTable.meta
        }
        config.diskVolumeEnabled = diskVolumeEnabled
        config.diskSpectralVolumeEnabled = diskSpectralVolumeEnabled
        config.diskVolumeLegacyEnabled = diskVolumeLegacyEnabled
        config.diskVolumeGRMHDEnabled = diskVolumeGRMHDEnabled
        config.diskVolumeThickEnabled = diskVolumeThickEnabled
        config.diskVolumeFormatArg = diskVolumeFormatArg
        config.diskVolumeR = diskVolumeR
        config.diskVolumePhi = diskVolumePhi
        config.diskVolumeZ = diskVolumeZ
        config.diskVolumeRMin = diskVolumeRMin
        config.diskVolumeRMax = diskVolumeRMax
        config.diskVolumeZMax = diskVolumeZMax
        config.diskVolumeTauScaleArg = diskVolumeTauScaleArg
        config.diskVolume0Data = diskVolume0Data
        config.diskVolume1Data = diskVolume1Data
        config.diskVolumePathArg = diskVolumeLegacyEnabled ? diskVolumePathArg : ""
        config.diskVol0PathResolved = diskVol0PathResolved
        config.diskVol1PathResolved = diskVol1PathResolved
        config.grmhdPhysicalUnitsV1 = grmhdPhysicalUnits.payload
        config.grmhdNativeGridV1 = grmhdPhysicalUnits.nativeGrid
        config.grmhdRuntimeNativePrimitiveSampling =
            grmhdPhysicalUnits.runtimeNativePrimitiveSampling
        config.grmhdPhysicalUnitsCalibrated = grmhdPhysicalUnits.calibrated
        config.grmhdExactPrimitiveVectors = grmhdPhysicalUnits.exactPrimitiveVectors
        config.grmhdFinitePositiveThetaeField =
            grmhdPhysicalUnits.finitePositiveThetaeField
        config.grmhdThetaeMinimum = grmhdPhysicalUnits.thetaeMinimum
        config.grmhdThetaeMaximum = grmhdPhysicalUnits.thetaeMaximum
        config.grmhdPhysicalUnitsSidecarRenderClassification =
            grmhdPhysicalUnits.sidecarRenderClassification
        config.grmhdPhysicalUnitsSidecarCalibrationScope =
            grmhdPhysicalUnits.sidecarCalibrationScope
        config.grmhdPhysicalUnitsMetadataSHA256 = grmhdPhysicalUnits.metadataSHA256
        config.grmhdNativeRendererSourceFileCount =
            grmhdPhysicalUnits.nativeRendererSourceFileCount
        config.grmhdNativeRendererSourceAggregateSHA256 =
            grmhdPhysicalUnits.nativeRendererSourceAggregateSHA256
        config.grmhdPhysicalUnitsStatus = grmhdPhysicalUnits.status
        config.grmhdAbsoluteFluxClaimAllowed = grmhdPhysicalUnits.absoluteFluxClaimAllowed
        config.grmhdUnitsReadbackPath = grmhdUnitsReadbackPath
        config.grmhdCovariantTransferRequested = grmhdCovariantTransfer.requested
        config.grmhdCovariantTransferEnabled = grmhdCovariantTransfer.enabled
        config.grmhdCovariantTransferStatus = grmhdCovariantTransfer.status
        config.visibleModeEnabled = visibleModeEnabled
        config.visibleTeffModelName = visibleTeffModelName
        config.visiblePolicyName = visiblePolicyName
        config.visibleEmissionModelName = visibleEmissionModelName
        config.diskGrmhdDebugName = diskGrmhdDebugName
        config.diskGrmhdDebugID = diskGrmhdDebugID
        config.diskNuObsHzArg = diskNuObsHzArg
        config.diskGrmhdDensityScaleArg = diskGrmhdDensityScaleArg
        config.diskGrmhdBScaleArg = diskGrmhdBScaleArg
        config.diskGrmhdEmissionScaleArg = diskGrmhdEmissionScaleArg
        config.diskGrmhdAbsorptionScaleArg = diskGrmhdAbsorptionScaleArg
        config.diskGrmhdVelScaleArg = diskGrmhdVelScaleArg
        config.grmhdBranchIsolationName = grmhdBranchIsolationName
        config.grmhdBranchIsolationID = grmhdBranchIsolationID
        config.grmhdTransportAlphaScaleArg = grmhdTransportAlphaScaleArg
        config.grmhdSmoothEmissionScaleArg = grmhdSmoothEmissionScaleArg
        config.grmhdCloudEmissionScaleArg = grmhdCloudEmissionScaleArg
        config.grmhdSmoothWeightName = grmhdSmoothWeightName
        config.grmhdSmoothWeightModeID = grmhdSmoothWeightModeID
        config.pcdDensityExpArg = pcdDensityExpArg
        config.pcdEmissivityScaleArg = pcdEmissivityScaleArg
        config.pcdOpacityScaleArg = pcdOpacityScaleArg
        config.pcdSeedArg = pcdSeedArg
        config.pcdStructureScaleArg = pcdStructureScaleArg
        config.pcdSpiralAmpArg = pcdSpiralAmpArg
        config.pcdSpiralPitchArg = pcdSpiralPitchArg
        config.pcdClumpContrastArg = pcdClumpContrastArg
        config.pcdHotCrescentArg = pcdHotCrescentArg
        config.pcdDebugFieldID = pcdDebugFieldID
        // Temporal AA needs the linear HDR intermediate as its accumulation seam
        // (passes are averaged in linear radiance, then tone-mapped once). Auto-
        // enable it for N>1 so `--taa-samples` works without also remembering
        // `--hdr-intermediate`; the GPU-full-compose path is left untouched.
        let taaWantsLinear32 = taaSamplesArg > 1 && composeGPU && !gpuFullCompose
        config.useLinear32Intermediate = useLinear32Intermediate || taaWantsLinear32
        if taaWantsLinear32 { config.linear32IntermediateRequested = true }
        config.taaSamplesArg = taaSamplesArg
        config.rayBundleEnabled = rayBundleEnabled
        config.rayBundleActive = rayBundleActive
        config.rayBundleJacobianActive = rayBundleJacobianActive
        config.traceInFlightOverrideArg = traceInFlightOverrideArg
        // The versioned worldline schedule is one bounded device-address-space
        // buffer. It does not constrain tile geometry or constant-buffer size.
        config.tileSize = tileSize
        config.composeLook = composeLook
        config.composeLookID = composeLookID
        config.composeDitherArg = composeDitherArg
        config.composeInnerEdgeArg = composeInnerEdgeArg
        config.composeSpectralStepArg = composeSpectralStepArg
        config.composeChunkArg = composeChunkArg
        config.exposureSamplesArg = exposureSamplesArg
        config.exposureArg = exposureArg
        config.exposureModeName = exposureModeName
        config.exposureModeID = exposureModeID
        config.exposureEVArg = exposureEVArg
        config.composePrecisionName = composePrecisionName
        config.composePrecisionID = composePrecisionID
        config.composeAnalysisMode = composeAnalysisMode
        config.autoExposureEnabled = autoExposureEnabled
        config.composeExposureBase = composeExposureBase
        config.composeExposure = composeExposure
        config.preserveHighlightColor = preserveHighlightColor
        config.presentationModeName = presentationModeName
        config.presentationModeID = presentationModeID
        config.cameraModelName = cameraModelName
        config.cameraModelID = cameraModelID
        config.composeCameraModelID = composeCameraModelID
        config.cameraProfileName = cameraProfileName
        config.cameraProfileID = cameraProfileID
        config.realismProfileName = realismProfileName
        config.realismProfileID = realismProfileID
        config.cameraProfileJSONPath = cameraProfileJSONPath
        config.cameraSceneR = visualSettings.cameraSceneR
        config.cameraSceneG = visualSettings.cameraSceneG
        config.cameraSceneB = visualSettings.cameraSceneB
        config.cameraDisplayR = visualSettings.cameraDisplayR
        config.cameraDisplayG = visualSettings.cameraDisplayG
        config.cameraDisplayB = visualSettings.cameraDisplayB
        config.cameraSensorParams = visualSettings.cameraSensorParams
        config.cameraNoiseParams = visualSettings.cameraNoiseParams
        config.cameraColorParams = visualSettings.cameraColorParams
        // Composing an existing raw: the compose camera's pixel angle (lensed
        // starfield footprint and magnification, glare angular scale) must be
        // that of the camera that traced the raw, which its sidecar records.
        if !composeHDRInputPath.isEmpty,
           let sidecar = try? Data(contentsOf: URL(fileURLWithPath: composeHDRInputPath + ".json")),
           let meta = try? JSONSerialization.jsonObject(with: sidecar) as? [String: Any],
           let rawFov = (meta["fov"] as? NSNumber)?.doubleValue,
           abs(rawFov - fovDeg) > 1e-9 * max(1.0, abs(rawFov)) {
            fail("--compose-hdr-in: --fov \(fovDeg) differs from the traced raw's fov \(rawFov) (\(composeHDRInputPath).json); pass --fov \(rawFov)")
        }
        let glarePixelAngleDeg = Float(max(1e-6, fovDeg / Double(max(width, 1))))
        config.cameraGlareParams = SIMD4<Float>(glarePixelAngleDeg, 0.08, 2.0, 0.55)
        config.cameraFlags = visualSettings.cameraFlags
        config.cameraPsfSigmaArg = cameraPsfSigmaArg
        config.cameraReadNoiseArg = cameraReadNoiseArg
        config.cameraShotNoiseArg = cameraShotNoiseArg
        config.cameraFlareStrengthArg = cameraFlareStrengthArg
        config.cameraBloomStrengthArg = Float(max(0.0, min(1.0, doubleArg("--camera-bloom", default: cinemaBloomLookSelected() ? 0.22 : 0.0))))
        config.cameraBloomRadiusArg = Float(max(1.0, min(512.0, doubleArg("--camera-bloom-radius", default: cinemaBloomLookSelected() ? 32.0 : 24.0))))
        config.physicalCameraEnabled = physicalCameraLookSelected()
        config.physicalCameraFilm = cinemaFilmLookSelected()
        if config.physicalCameraEnabled {
            guard config.presentationModeID != 1, config.presentationModeID != 4, config.cameraModelID != 3 else {
                fail("--look \(config.composeLook) is a cinema camera; it does not combine with scientific, camera-raw or eye presentation")
            }
            // Effects the physical camera replaces: refuse them rather than
            // ignore them silently. A zero value is accepted.
            let replaced = ["--camera-bloom", "--camera-flare", "--camera-psf-sigma", "--camera-read-noise",
                            "--camera-shot-noise", "--camera-diffraction", "--camera-dof-strength"]
                .filter { cliArguments.contains($0) && doubleArg($0, default: 0) != 0 }
            if !replaced.isEmpty || cameraPhotonNoiseEnabled {
                fail("--look \(config.composeLook) replaces these camera effects; remove \((replaced + (cameraPhotonNoiseEnabled ? ["--camera-photon-noise"] : [])).joined(separator: ", "))")
            }
            let mist = doubleArg("--lens-mist", default: 0.10), noise = stringArg("--lens-noise", default: "on").lowercased()
            guard mist >= 0, mist <= 0.5 else { fail("--lens-mist must be within 0...0.5 (got \(mist))") }
            guard noise == "on" || noise == "off" else { fail("--lens-noise must be on or off (got \(noise))") }
            config.physicalCameraMist = mist
            config.physicalCameraNoise = noise == "on"
            if config.physicalCameraFilm {
                guard (2...22).contains(cameraFNumberArg) else { fail("--look cinema-film has an f/2 lens; --camera-f-number must be within 2...22 (got \(cameraFNumberArg))") }
                guard (100...25600).contains(cameraISOArg) else { fail("--look cinema-film needs --camera-iso within 100...25600 (got \(cameraISOArg))") }
            }
        } else if cliArguments.contains("--lens-mist") || cliArguments.contains("--lens-noise") {
            fail("--lens-mist and --lens-noise need --look cinema-film or hdr-rich-mist")
        }
        if cliArguments.contains("--camera-nd") {
            let nd = doubleArg("--camera-nd", default: 0)
            guard config.physicalCameraFilm, config.exposureModeID == 2 else {
                fail("--camera-nd needs --look cinema-film with --exposure-mode photographic")
            }
            guard nd >= 0, nd <= 40 else { fail("--camera-nd must be within 0...40 stops (got \(nd))") }
            config.physicalCameraND = nd
        }
        config.cameraFNumberArg = cameraFNumberArg
        config.cameraISOArg = cameraISOArg
        config.cameraShutterSecondsArg = cameraShutterSecondsArg
        config.photographicExposureScale = photographicExposureScale
        config.photographicCalibrationName = photographicCalibrationName
        config.cameraLuminanceScaleArg = cameraLuminanceScaleArg
        config.photometricSaturationLuminance = photometricSaturationLuminance
        config.motionBlurSamplesArg = motionBlurSamplesArg
        config.motionBlurTimeLapseArg = motionBlurTimeLapseArg
        config.shutterFlowTimeSpan = shutterFlowTimeSpan
        config.eyePhotometricEnabled = eyePhotometricEnabled
        config.eyeNDArg = eyeNDArg
        config.eyeAdaptationArg = eyeAdaptationArg
        config.eyeTargetLuminanceArg = eyeTargetLuminanceArg
        config.eyeWhiteMultipleArg = eyeWhiteMultipleArg
        config.cameraPhotonNoiseEnabled = cameraPhotonNoiseEnabled
        config.cameraPhotonParams = cameraPhotonParamsResolved
        config.cameraDiffractionParams = cameraDiffractionParamsResolved
        config.composeCameraPsfSigmaArg = composeCameraPsfSigmaArg
        config.composeCameraReadNoiseArg = composeCameraReadNoiseArg
        config.composeCameraShotNoiseArg = composeCameraShotNoiseArg
        config.composeCameraFlareStrengthArg = composeCameraFlareStrengthArg
        config.backgroundModeName = backgroundModeName
        config.backgroundModeID = backgroundModeID
        config.backgroundStarDensityArg = backgroundStarDensityArg
        config.backgroundStarStrengthArg = backgroundStarStrengthArg
        config.backgroundNebulaStrengthArg = backgroundNebulaStrengthArg
        config.skyCatalogPath = stringArg("--sky-catalog", default: "")
        config.skyCatalogGainArg = Float(doubleArg("--sky-catalog-gain", default: 20.0))
        if backgroundModeID == 2 {
            if config.skyCatalogPath.isEmpty {
                fail("--background sky-absolute requires --sky-catalog (the procedural starfield has no physical scale)")
            }
            if flagArgAny(["--sky-catalog-gain", "--bg-star-strength", "--bg-nebula-strength"]) {
                fail("--background sky-absolute takes no sky gain: --sky-catalog-gain, --bg-star-strength and --bg-nebula-strength are display-domain controls")
            }
        }
        if !config.skyCatalogPath.isEmpty {
            if backgroundModeID == 0 {
                fail("--sky-catalog requires --background stars")
            }
            if !(config.skyCatalogGainArg > 0.0) || !config.skyCatalogGainArg.isFinite {
                fail("--sky-catalog-gain must be a positive finite number")
            }
        }
        config.c = c
        config.G = G
        config.k = k
        config.M = M
        config.rsD = rsD
        config.reD = reD
        config.heD = heD
        config.camXFactor = camXFactor
        config.camYFactor = camYFactor
        config.camZFactor = camZFactor
        config.fovDeg = fovDeg
        config.rollDeg = rollDeg
        config.observerFrameRequested = observerWorldlineResolution?.modeName ?? observerResolution.requestedName
        config.observerFrameResolved = observerWorldlineResolution?.modeName ?? observerResolution.resolvedName
        config.observerBoostBase = observerResolution.boostBaseName
        config.observerBetaR = observerResolution.betaR
        config.observerBetaTheta = observerResolution.betaTheta
        config.observerBetaPhi = observerResolution.betaPhi
        config.observerOrbitStability = observerWorldlineResolution?.stability ?? observerResolution.stability
        config.observerStateV1 = observerWorldlineResolution?.initialState ?? observerResolution.state
        if let worldline = observerWorldlineResolution {
            config.observerWorldlineEnabled = true
            config.observerWorldlineMode = worldline.modeName
            config.observerWorldlineAttitude = worldline.attitudeName
            config.observerShutterMode = worldline.shutterName
            config.observerSourceTiming = worldline.sourceTimingName
            config.observerSlowLightPeriodicFixtureEnabled =
                worldline.slowLightPeriodicFixtureEnabled
            config.observerTauOpenSeconds = worldline.tauOpenSeconds
            config.observerTauCloseSeconds = worldline.tauCloseSeconds
            config.observerAcquisitionEndSeconds = worldline.acquisitionEndSeconds
            config.observerRollingRowDelaySeconds = worldline.rowDelaySeconds
            config.observerShutterSamplesPerRow = worldline.samplesPerRow
            config.observerWorldlineTransportSteps = worldline.transportSteps
            config.observerWorldlineTransportValidationSteps = worldline.transportValidationSteps
            config.observerWorldlineTransportRefinementMax = worldline.transportRefinementMax
            config.observerWorldlineScheduleBytes = worldline.samples.count
                * MemoryLayout<ObserverWorldlineSampleV1>.stride
            config.observerWorldlineMaxBatchBytes = config.observerWorldlineScheduleBytes
            config.observerWorldlineHeaderV1 = worldline.header
            config.observerWorldlineSamplesV1 = worldline.samples
            config.observerWorldlineAccelerationsBL = worldline.accelerationsBL
            config.observerApparentRotationV1 = worldline.apparentRotation
            config.observerApparentRotationEventsV1 = worldline.apparentRotationEventsForReadback
            config.observerWorldlineReadbackPath = worldline.readbackPath
            config.observerWorldlineRadianceOutPath = worldline.radianceOutPath
            config.observerSlowLightReadbackPath =
                worldline.slowLightReadbackPath
            config.observerSlowLightReadbackBytes =
                observerSlowLightReadbackBytes
        }
        if let diagnostic = ksObserverWorldlineDiagnosticResolution {
            config.ksObserverWorldlineDiagnosticEnabled = true
            config.ksObserverWorldlineReadbackPath = diagnostic.readbackPath
            config.ksObserverWorldlineHeaderV2 = diagnostic.header
            config.ksObserverWorldlineSamplesV2 = diagnostic.samples
            config.ksObserverWorldlineEvidenceV1 = diagnostic.evidence
            config.ksObserverWorldlineMaxHamiltonianDrift =
                diagnostic.maxHamiltonianDrift
            config.ksObserverWorldlineMaxGramDrift =
                diagnostic.maxGramDrift
            config.ksObserverWorldlineMaxOrientationDrift =
                diagnostic.maxOrientationDrift
            config.ksObserverWorldlineAcceptedSteps =
                diagnostic.totalAcceptedSteps
            config.ksObserverWorldlineRejectedSteps =
                diagnostic.totalRejectedSteps
        }
        config.rcp = rcp
        config.diskHFactor = diskHFactor
        config.maxStepsArg = maxStepsArg
        config.hArg = hArg
        config.spinArg = spinArg
        config.kerrSubstepsArg = kerrSubstepsArg
        config.kerrTolArg = kerrTolArg
        config.kerrEscapeMultArg = kerrEscapeMultArg
        config.kerrRadialScaleArg = kerrRadialScaleArg
        config.kerrAzimuthScaleArg = kerrAzimuthScaleArg
        config.kerrImpactScaleArg = kerrImpactScaleArg
        config.diskFlowTimeArg = diskFlowTimeArg
        config.diskTimeSweepTimes = diskTimeSweepTimes
        config.diskTimeSweepDir = diskTimeSweepDir
        config.diskTimeSweepStart = diskTimeSweepStart
        if !videoOutPath.isEmpty && ksVolumeEnabled {
            fail("--video-out is not available on the KS volume sweep yet; it writes per-frame images", code: 2)
        }
        config.videoOutPath = videoOutPath
        config.videoFPS = videoFPS
        config.videoCRF = videoCRF
        config.imageBitDepth = imageBitDepth
        config.hdrOutputPQ = hdrOutputPQ
        config.hdrRefWhite = hdrRefWhite
        config.hdrPeak = hdrPeak
        config.hdrKnee = hdrKnee
        config.volumePathCacheSweep = !diskTimeSweepTimes.isEmpty && ksVolumeEnabled
        config.volumePathCacheEnabled = ProcessInfo.processInfo.environment["BH_PATH_CACHE"] != "0"
        config.volumePathCacheMiB = max(64, intArg("--path-cache-mib", default: 2048))
        config.diskTimeSweepBatch = max(1, intArg("--disk-time-sweep-batch", default: 8))
        let adaptiveSSAATau = doubleArg("--adaptive-ssaa", default: 0)
        if adaptiveSSAATau != 0 {
            guard adaptiveSSAATau > 0 && adaptiveSSAATau.isFinite else {
                fail("--adaptive-ssaa needs a positive contrast threshold", code: 2)
            }
            if downsampleArg != 2 { fail("--adaptive-ssaa needs --ssaa 2 (--downsample 2)", code: 2) }
            if taaSamplesArg != 1 { fail("--adaptive-ssaa cannot be combined with --taa-samples", code: 2) }
            if rayBundleActive { fail("--adaptive-ssaa cannot be combined with --ray-bundle", code: 2) }
            if !diskTimeSweepTimes.isEmpty && !config.volumePathCacheSweep {
                fail("--adaptive-ssaa with --disk-time-sweep needs the KS volume route (path-cache sweep)", code: 2)
            }
            if !(composeGPU && !gpuFullCompose) { fail("--adaptive-ssaa needs the GPU HDR-intermediate compose path", code: 2) }
            if config.ksPrimaryCandidateEnabled { fail("--adaptive-ssaa cannot be combined with the KS primary candidate kernel", code: 2) }
            if config.observerWorldlineEnabled { fail("--adaptive-ssaa cannot be combined with --observer-worldline", code: 2) }
            config.useLinear32Intermediate = true
            config.linear32IntermediateRequested = true
        }
        config.adaptiveSSAATau = adaptiveSSAATau
        config.diskOrbitalBoostArg = resolvedDiskOrbitalBoostArg
        config.diskRadialDriftArg = resolvedDiskRadialDriftArg
        config.diskTurbulenceArg = diskTurbulenceArg
        config.diskOrbitalBoostInnerArg = resolvedDiskOrbitalBoostInnerArg
        config.diskOrbitalBoostOuterArg = resolvedDiskOrbitalBoostOuterArg
        config.diskRadialDriftInnerArg = resolvedDiskRadialDriftInnerArg
        config.diskRadialDriftOuterArg = resolvedDiskRadialDriftOuterArg
        config.diskTurbulenceInnerArg = diskTurbulenceInnerArg
        config.diskTurbulenceOuterArg = diskTurbulenceOuterArg
        config.diskFlowStepArg = diskFlowStepArg
        config.diskFlowStepsArg = diskFlowStepsArg
        config.diskMdotEddArg = diskMdotEddArg
        config.diskRadiativeEfficiencyArg = diskRadiativeEfficiencyArg
        config.diskPlungeFloorArg = diskPlungeFloorArg
        config.diskThickScaleArg = diskThickScaleArg
        config.diskColorFactorArg = diskColorFactorArg
        config.diskReturningRadArg = diskReturningRadArg
        config.diskPrecisionTextureArg = diskPrecisionTextureArg
        config.diskPrecisionCloudsEnabled = diskPrecisionCloudsEnabled
        config.diskCloudCoverageArg = diskCloudCoverageArg
        config.diskCloudOpticalDepthArg = diskCloudOpticalDepthArg
        config.diskCloudPorosityArg = diskCloudPorosityArg
        config.diskCloudShadowStrengthArg = diskCloudShadowStrengthArg
        config.diskReturnBouncesArg = diskReturnBouncesArg
        config.diskRTStepsArg = diskRTStepsArg
        config.diskScatteringAlbedoArg = diskScatteringAlbedoArg
        config.diskPolarizedRTEnabled = diskPolarizedRTEnabled
        config.diskPolarizationFracArg = diskPolarizationFracArg
        config.diskFaradayRotScaleArg = diskFaradayRotScaleArg
        config.diskFaradayConvScaleArg = diskFaradayConvScaleArg
        config.visibleSamplesArg = visibleSamplesArg
        config.visibleTeffModelID = visibleTeffModelID
        config.visibleTeffT0Arg = visibleTeffT0Resolved
        config.visibleTeffR0RsArg = visibleTeffR0RsArg
        config.visibleTeffPArg = visibleTeffPArg
        config.visibleBhMassArg = visibleBhMassArg
        config.visibleMdotArg = visibleMdotArg
        config.visibleRInRsArg = visibleRInRsArg
        config.photosphereRhoThresholdResolved = photosphereRhoThresholdResolved
        config.visibleExpressiveMode = visibleExpressiveMode
        config.visibleEmissionModelID = visibleEmissionModelID
        config.visibleSynchAlphaArg = visibleSynchAlphaArg
        config.visibleSynchScaleArg = visibleSynchScaleArg
        config.visibleKappaArg = visibleKappaArg
        config.thinPhotosphereEnabled = thinPhotosphereEnabled
        config.thinRadialTaperEnabled = thinRadialTaperEnabled
        config.thinHOverRBaseArg = thinHOverRBaseArg
        config.thinHOverRInnerArg = thinHOverRInnerArg
        config.thinHOverROuterArg = thinHOverROuterArg
        config.thinWeightPowerEmissionArg = thinWeightPowerEmissionArg
        config.thinWeightPowerAbsorptionArg = thinWeightPowerAbsorptionArg
        config.coronaLayerEnabled = coronaLayerEnabled
        config.coronaHOverRArg = coronaHOverRArg
        config.coronaWeightPowerArg = coronaWeightPowerArg
        config.visibleThermalTransferModeID = visibleThermalTransferModeID
        config.coolAbsorptionEnabled = coolAbsorptionEnabled
        config.coolDustToGasArg = coolDustToGasArg
        config.coolDustKappaVArg = coolDustKappaVArg
        config.coolDustBetaArg = coolDustBetaArg
        config.coolDustTSubArg = coolDustTSubArg
        config.coolDustTWidthArg = coolDustTWidthArg
        config.coolGasKappa0Arg = coolGasKappa0Arg
        config.coolGasNuSlopeArg = coolGasNuSlopeArg
        config.coolClumpStrengthArg = coolClumpStrengthArg
        config.rayBundleJacobianStrengthArg = rayBundleJacobianStrengthArg
        config.rayBundleFootprintClampArg = rayBundleFootprintClampArg
        config.visibleTeffR0Meters = visibleTeffR0Meters
        config.visibleRInMeters = visibleRInMeters
        config.diskInnerRadiusCompose = diskInnerRadiusCompose
        config.diskHorizonRadiusCompose = diskHorizonRadiusCompose
        config.camPos = camPos
        config.z = z
        config.planeX = planeX
        config.planeY = planeY
        config.d = d
        config.renderConfigLine = ParamsBuilderSummary.renderConfigLine(
            preset: preset,
            width: width,
            height: height,
            camXFactor: camXFactor,
            camYFactor: camYFactor,
            camZFactor: camZFactor,
            fovDeg: fovDeg,
            rollDeg: rollDeg,
            rcp: rcp,
            diskHFactor: diskHFactor,
            maxStepsArg: maxStepsArg,
            metricName: metricName,
            spinArg: spinArg,
            kerrSubstepsArg: kerrSubstepsArg,
            kerrTolArg: kerrTolArg,
            kerrEscapeMultArg: kerrEscapeMultArg,
            kerrRadialScaleArg: kerrRadialScaleArg,
            kerrAzimuthScaleArg: kerrAzimuthScaleArg,
            kerrImpactScaleArg: kerrImpactScaleArg,
            diskModelResolved: diskModelResolved,
            diskFlowTimeArg: diskFlowTimeArg,
            diskOrbitalBoostArg: resolvedDiskOrbitalBoostArg,
            diskRadialDriftArg: resolvedDiskRadialDriftArg,
            diskTurbulenceArg: diskTurbulenceArg,
            diskOrbitalBoostInnerArg: resolvedDiskOrbitalBoostInnerArg,
            diskOrbitalBoostOuterArg: resolvedDiskOrbitalBoostOuterArg,
            diskRadialDriftInnerArg: resolvedDiskRadialDriftInnerArg,
            diskRadialDriftOuterArg: resolvedDiskRadialDriftOuterArg,
            diskTurbulenceInnerArg: diskTurbulenceInnerArg,
            diskTurbulenceOuterArg: diskTurbulenceOuterArg,
            diskFlowStepArg: diskFlowStepArg,
            diskFlowStepsArg: diskFlowStepsArg,
            diskPhysicsModeID: diskPhysicsModeID,
            diskPhysicsModeArg: diskPhysicsModeArg,
            diskMdotEddArg: diskMdotEddArg,
            diskRadiativeEfficiencyArg: diskRadiativeEfficiencyArg,
            diskPlungeFloorArg: diskPlungeFloorArg,
            diskThickScaleArg: diskThickScaleArg,
            diskColorFactorArg: diskColorFactorArg,
            diskReturningRadArg: diskReturningRadArg,
            diskReturnBouncesArg: diskReturnBouncesArg,
            diskRTStepsArg: diskRTStepsArg,
            diskScatteringAlbedoArg: diskScatteringAlbedoArg,
            diskPrecisionTextureArg: diskPrecisionTextureArg,
            diskPrecisionCloudsEnabled: diskPrecisionCloudsEnabled,
            diskCloudCoverageArg: diskCloudCoverageArg,
            diskCloudOpticalDepthArg: diskCloudOpticalDepthArg,
            diskCloudPorosityArg: diskCloudPorosityArg,
            diskCloudShadowStrengthArg: diskCloudShadowStrengthArg,
            diskAtlasEnabled: diskAtlasEnabled,
            diskAtlasWidth: diskAtlasWidth,
            diskAtlasHeight: diskAtlasHeight,
            diskAtlasTempScaleArg: diskAtlasTempScaleArg,
            diskAtlasDensityBlendArg: diskAtlasDensityBlendArg,
            diskAtlasVrScaleArg: resolvedDiskAtlasVrScaleArg,
            diskAtlasVphiScaleArg: resolvedDiskAtlasVphiScaleArg,
            diskAtlasRMin: diskAtlasRMin,
            diskAtlasRMax: diskAtlasRMax,
            diskAtlasRWarp: effectiveDiskAtlasRWarp,
            diskVolumeEnabled: diskVolumeEnabled,
            diskVolumeR: diskVolumeR,
            diskVolumePhi: diskVolumePhi,
            diskVolumeZ: diskVolumeZ,
            diskVolumeRMin: diskVolumeRMin,
            diskVolumeRMax: diskVolumeRMax,
            diskVolumeZMax: diskVolumeZMax,
            diskVolumeTauScaleArg: diskVolumeTauScaleArg,
            pcdDensityExpArg: pcdDensityExpArg,
            pcdEmissivityScaleArg: pcdEmissivityScaleArg,
            pcdOpacityScaleArg: pcdOpacityScaleArg,
            pcdSeedArg: pcdSeedArg,
            pcdStructureScaleArg: pcdStructureScaleArg,
            pcdSpiralAmpArg: pcdSpiralAmpArg,
            pcdSpiralPitchArg: pcdSpiralPitchArg,
            pcdClumpContrastArg: pcdClumpContrastArg,
            pcdHotCrescentArg: pcdHotCrescentArg,
            rayBundleEnabled: rayBundleEnabled,
            rayBundleActive: rayBundleActive,
            rayBundleJacobianActive: rayBundleJacobianActive,
            rayBundleJacobianStrengthArg: rayBundleJacobianStrengthArg,
            rayBundleFootprintClampArg: rayBundleFootprintClampArg,
            composeLook: composeLook,
            presentationModeName: presentationModeName,
            cameraModelName: cameraModelName,
            cameraProfileName: cameraProfileName,
            realismProfileName: realismProfileName,
            cameraPsfSigmaArg: cameraPsfSigmaArg,
            cameraReadNoiseArg: cameraReadNoiseArg,
            cameraShotNoiseArg: cameraShotNoiseArg,
            cameraFlareStrengthArg: cameraFlareStrengthArg,
            backgroundModeName: backgroundModeName,
            backgroundStarDensityArg: backgroundStarDensityArg,
            backgroundStarStrengthArg: backgroundStarStrengthArg,
            backgroundNebulaStrengthArg: backgroundNebulaStrengthArg,
            tileSize: tileSize,
            composeGPU: composeGPU,
            gpuFullCompose: gpuFullCompose,
            discardCollisionOutput: discardCollisionOutput,
            useLinear32Intermediate: useLinear32Intermediate,
            traceHDRDirectMode: traceHDRDirectMode,
            downsampleArg: downsampleArg,
            composeAnalysisMode: composeAnalysisMode
        )
        config.renderConfigLine += ", observer=(requested=\(observerResolution.requestedName),resolved=\(observerResolution.resolvedName),base=\(observerResolution.boostBaseName),beta_r=\(observerResolution.betaR),beta_theta=\(observerResolution.betaTheta),beta_phi=\(observerResolution.betaPhi),orbit=\(observerResolution.stability),abi=ObserverStateV1)"
        if let worldline = observerWorldlineResolution {
            config.renderConfigLine += ", observerWorldline=(mode=\(worldline.modeName),attitude=\(worldline.attitudeName),shutter=\(worldline.shutterName),samplesPerRow=\(worldline.samplesPerRow),events=\(worldline.samples.count),sourceTiming=\(worldline.sourceTimingName),slowLightPeriodicFixture=\(worldline.slowLightPeriodicFixtureEnabled),abi=ObserverWorldlineHeaderV1/buffer6+ObserverWorldlineSampleV1/buffer7)"
        }
        if let diagnostic = ksObserverWorldlineDiagnosticResolution {
            config.renderConfigLine +=
                ", ksObserverWorldlineDiagnostic=(events=\(diagnostic.samples.count)," +
                "spins=5,checkpointsPerSpin=3,coordinates=cartesian-ingoing-kerr-schild," +
                "abi=ObserverWorldlineHeaderKSV2+ObserverWorldlineSampleKSV2," +
                "traceBinding=none,productionCutover=false)"
        }
        if diskPhysicsModeID == 3 {
            config.grmhdConfigLine = ParamsBuilderSummary.grmhdConfigLine(
                diskVol0PathResolved: diskVol0PathResolved,
                diskVol1PathResolved: diskVol1PathResolved,
                diskNuObsHzArg: diskNuObsHzArg,
                diskGrmhdDensityScaleArg: diskGrmhdDensityScaleArg,
                diskGrmhdBScaleArg: diskGrmhdBScaleArg,
                diskGrmhdEmissionScaleArg: diskGrmhdEmissionScaleArg,
                diskGrmhdAbsorptionScaleArg: diskGrmhdAbsorptionScaleArg,
                diskGrmhdVelScaleArg: diskGrmhdVelScaleArg,
                diskPolarizedRTEnabled: diskPolarizedRTEnabled,
                diskPolarizationFracArg: diskPolarizationFracArg,
                diskFaradayRotScaleArg: diskFaradayRotScaleArg,
                diskFaradayConvScaleArg: diskFaradayConvScaleArg,
                diskGrmhdDebugName: diskGrmhdDebugName
            )
            config.grmhdConfigLine += ", physicalUnits=(status=\(grmhdPhysicalUnits.status),role=verified-input-scale-bridge-only,sidecarClassification=\(grmhdPhysicalUnits.sidecarRenderClassification),sidecarCalibrationScope=\(grmhdPhysicalUnits.sidecarCalibrationScope),abi=GRMHDPhysicalUnitsV1/96-byte/buffer5,exactPrimitiveVectors=\(grmhdPhysicalUnits.exactPrimitiveVectors),finitePositiveThetaeField=\(grmhdPhysicalUnits.finitePositiveThetaeField),thetaeRange=[\(grmhdPhysicalUnits.thetaeMinimum),\(grmhdPhysicalUnits.thetaeMaximum)],absoluteFluxClaimAllowed=false,metaSHA256=\(grmhdPhysicalUnitsMetadataLabel)), covariantTransfer=(runtimeContract=\(grmhdCovariantTransfer.enabled ? "runtime-gated-rt-cov-1b-candidate-v1" : "not-active"),requested=\(grmhdCovariantTransfer.requested),enabled=\(grmhdCovariantTransfer.enabled),fc6=\(grmhdCovariantTransfer.enabled ? 1 : 0),boundary=zero-incident-radiance,status=\(grmhdCovariantTransfer.status))"
            config.visibleConfigLine = ParamsBuilderSummary.visibleConfigLine(
                visibleModeEnabled: visibleModeEnabled,
                visiblePolicyName: visiblePolicyName,
                visibleSamplesArg: visibleSamplesArg,
                visibleTeffModelName: visibleTeffModelName,
                visibleTeffT0Arg: visibleTeffT0Resolved,
                visibleTeffR0RsArg: visibleTeffR0RsArg,
                visibleTeffPArg: visibleTeffPArg,
                visibleBhMassArg: visibleBhMassArg,
                visibleMdotArg: visibleMdotArg,
                visibleRInRsArg: visibleRInRsArg,
                photosphereRhoThresholdResolved: photosphereRhoThresholdResolved,
                visibleEmissionModelName: visibleEmissionModelName,
                visibleSynchAlphaArg: visibleSynchAlphaArg,
                visibleSynchScaleArg: visibleSynchScaleArg,
                visibleKappaArg: visibleKappaArg,
                thinPhotosphereEnabled: thinPhotosphereEnabled,
                thinRadialTaperEnabled: thinRadialTaperEnabled,
                thinHOverRBaseArg: thinHOverRBaseArg,
                thinHOverRInnerArg: thinHOverRInnerArg,
                thinHOverROuterArg: thinHOverROuterArg,
                thinWeightPowerEmissionArg: thinWeightPowerEmissionArg,
                thinWeightPowerAbsorptionArg: thinWeightPowerAbsorptionArg,
                coronaLayerEnabled: coronaLayerEnabled,
                coronaHOverRArg: coronaHOverRArg,
                coronaWeightPowerArg: coronaWeightPowerArg,
                visibleThermalTransferModeID: visibleThermalTransferModeID,
                coolAbsorptionEnabled: coolAbsorptionEnabled,
                coolDustToGasArg: coolDustToGasArg,
                coolDustKappaVArg: coolDustKappaVArg,
                coolDustBetaArg: coolDustBetaArg,
                coolDustTSubArg: coolDustTSubArg,
                coolDustTWidthArg: coolDustTWidthArg,
                coolGasKappa0Arg: coolGasKappa0Arg,
                coolGasNuSlopeArg: coolGasNuSlopeArg,
                coolClumpStrengthArg: coolClumpStrengthArg,
                exposureModeName: exposureModeName,
                exposureEVArg: exposureEVArg,
                rayBundleEnabled: rayBundleEnabled,
                rayBundleActive: rayBundleActive,
                rayBundleJacobianActive: rayBundleJacobianActive,
                rayBundleJacobianStrengthArg: rayBundleJacobianStrengthArg,
                rayBundleFootprintClampArg: rayBundleFootprintClampArg
            )
        }

        var params = ParamsBuilder.buildPackedParams(from: config)
        accretionModel.buildPackedFields(into: &params, from: diskPolicy)
        if diskSpectralVolumeEnabled {
            // The accretion-model hook re-applies the precision-cloud-gated
            // values after the generic pack. The spectral volume's
            // clumpy-atmosphere coverage is independent of the legacy Perlin
            // cloud system, so restore the resolved knob.
            params.diskCloudCoverage = Float(diskCloudCoverageArg)
        }
        if diskPhysicsModeID == 3 && visibleModeEnabled {
            // The accretion-model hook writes precision-mode defaults after the
            // generic pack step. GRMHD visible uses this field as its state/flow
            // contrast strength, so preserve the resolved visible policy value.
            params.diskPrecisionTexture = Float(diskPrecisionTextureArg)
        }

        // Returning radiation (disk self-irradiation): compute the experimental
        // Kerr-geodesic enhancement profile E(r) once per explicit opt-in and pack it as a
        // 16-sample log-r LUT. Inert (E == 1) when the strength is 0 or the physics
        // mode has its own transfer (GRMHD).
        if let profile = ReturningRadiation.packedProfile(
            metric: metricArg,
            spin: spinArg,
            rsMeters: rsD,
            rInMeters: diskInnerRadiusM(metric: metricArg, spin: spinArg, rs: rsD),
            rOutMeters: config.reD,
            strength: Double(params.diskReturningRad),
            bounces: Int(params.diskReturnBounces),
            physicsModeID: diskPhysicsModeID
        ) {
            params.returnRadEnabled = 1
            params.returnRadRInM = profile.rInMeters
            params.returnRadInvLogSpan = profile.invLogSpan
            params.returnRadLut0 = SIMD4<Float>(profile.lut[0], profile.lut[1], profile.lut[2], profile.lut[3])
            params.returnRadLut1 = SIMD4<Float>(profile.lut[4], profile.lut[5], profile.lut[6], profile.lut[7])
            params.returnRadLut2 = SIMD4<Float>(profile.lut[8], profile.lut[9], profile.lut[10], profile.lut[11])
            params.returnRadLut3 = SIMD4<Float>(profile.lut[12], profile.lut[13], profile.lut[14], profile.lut[15])
            let r = profile.result
            let lutText = profile.lut.map { String(format: "%.4f", $0) }.joined(separator: " ")
            ParamsBuilderDiagnostics.emit(lines: [
                String(format: "returning-radiation: paths=%.2f%% incident-power=%.2f%% captured=%.2f%% peakE=%.4f (spin=%.3f, experimental geodesic transfer)",
                       r.returningFraction * 100, r.returnedIncidentPowerFraction * 100,
                       r.capturedFraction * 100, profile.lut.max() ?? 1.0, (metricArg == 0) ? 0.0 : spinArg),
                "returning-radiation E(r) LUT: \(lutText)"
            ])
        } else if params.diskReturningRad > 1e-8 && diskPhysicsModeID != 3 {
            params.diskReturningRad = 0
            ParamsBuilderDiagnostics.emit(lines: [
                "warn: returning-radiation LUT rejected by invariant gates; correction disabled for this render"
            ])
        }

        return BuiltParams(
            rawArguments: logical.rawArguments,
            runRegression: false,
            printPackedLayout: false,
            validatePackedABI: false,
            dumpPackedParamsPath: logical.dumpPackedParamsPath,
            resolvedConfig: config,
            packedParams: params
        )
    }
}


/// KS-VOL-4 column normalisation w(p, kappa_c) of mri-eddy-volume-v1: the
/// smooth column int_0^4 k(u) du over the annulus mean of the clumpy one
/// under gN ~ N(0, 1), k(u) = sqrt(2/pi) exp(-u^2/2) and
/// C = smoothstep(z_p - 0.35, z_p + 0.35, gN - (u/kappa)^2).  Mirrors
/// column_norm() in scripts/validate_kerr_ks_volume_sample_metal.py; 1 for
/// the smooth layer (p or sigma <= 1e-4, as the tracer).
func ksVolumeColumnNormV1(porosity: Double, sigma: Double, aspect: Double) -> Double {
    if porosity <= 1e-4 || sigma <= 1e-4 { return 1.0 }
    let ramp = 0.35
    let glX = [0.1834346424956498, 0.5255324099163290, 0.7966664774136267, 0.9602898564975363]
    let glW = [0.3626837833783620, 0.3137066458778873, 0.2223810344533745, 0.1012285362903763]
    func integrate(_ lo: Double, _ hi: Double, _ panels: Int, _ f: (Double) -> Double) -> Double {
        guard hi > lo else { return 0.0 }
        let w = (hi - lo) / Double(panels)
        var total = 0.0
        for k in 0..<panels {
            let c = lo + (Double(k) + 0.5) * w
            let h = 0.5 * w
            for i in 0..<4 { total += glW[i] * (f(c - h * glX[i]) + f(c + h * glX[i])) }
        }
        return total * 0.5 * w
    }
    // disk_std_normal_quantile (A&S 26.2.23): part of the model definition.
    let q = min(max(porosity, 1e-6), 1.0 - 1e-6)
    let pp = q < 0.5 ? q : 1.0 - q
    let t = (-2.0 * log(pp)).squareRoot()
    var zp = t - (2.515517 + 0.802853 * t + 0.010328 * t * t)
        / (1.0 + 1.432788 * t + 0.189269 * t * t + 0.001308 * t * t * t)
    if q < 0.5 { zp = -zp }
    let kern: (Double) -> Double = { u in (2.0 / Double.pi).squareRoot() * exp(-0.5 * u * u) }
    func smoothstep(_ x: Double) -> Double {
        let s = min(max((x - (zp - ramp)) / (2.0 * ramp), 0.0), 1.0)
        return s * s * (3.0 - 2.0 * s)
    }
    func clumpColumn(_ g: Double) -> Double {
        var cuts = [0.0, 4.0]
        for e in [zp - ramp, zp + ramp] where g > e {
            let b = aspect * (g - e).squareRoot()
            if b > 0.0 && b < 4.0 { cuts.append(b) }
        }
        cuts.sort()
        var sum = 0.0
        for i in 0..<(cuts.count - 1) {
            sum += integrate(cuts[i], cuts[i + 1], 6) { u in
                smoothstep(g - (u / aspect) * (u / aspect)) * kern(u)
            }
        }
        return sum
    }
    let smooth = integrate(0.0, 4.0, 24, kern)
    var gCuts = [-9.0, zp - ramp, zp + ramp, 9.0]
    gCuts.sort()
    var mean = 0.0
    for i in 0..<(gCuts.count - 1) {
        mean += integrate(gCuts[i], gCuts[i + 1], 40) { g in
            exp(-0.5 * g * g) / (2.0 * Double.pi).squareRoot() * clumpColumn(g)
        }
    }
    return mean > 0.0 ? smooth / mean : 1.0
}
