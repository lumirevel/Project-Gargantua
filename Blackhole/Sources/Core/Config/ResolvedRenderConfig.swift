import Foundation
import simd

struct ResolvedRenderConfig {
    var width: Int = 0
    var height: Int = 0
    var preset: String = "balanced"
    var outPath: String = "collisions.bin"
    var linear32OutPath: String = ""
    var composeHDRInputPath: String = ""
    var composeExternalHDRInput: Bool = false
    var imageOutPath: String = ""
    // The three fields above remain the signed, user-requested logical output
    // names. Paper-grade execution attaches a host-only transaction after
    // admission and writes only to these derived staging paths.
    var executionOutPath: String {
        scientificOutputTransaction?.executionPaths.collision64 ?? outPath
    }
    var executionLinear32OutPath: String {
        scientificOutputTransaction?.executionPaths.hdr32 ?? linear32OutPath
    }
    var executionImageOutPath: String {
        scientificOutputTransaction?.executionPaths.image ?? imageOutPath
    }
    var composeGPU: Bool = false
    var gpuFullCompose: Bool = false
    // Set by the warm `--serve` preview loop. Forces full-frame compose so the
    // legacy tile-first paths (perlin / physicsMode 1) don't take the tiled compose
    // route, which corrupts or GPU-hangs when a warm runtime renders at a resolution
    // other than its launch size (the refine ladder). Preview resolutions are tiny,
    // so full-frame always fits and matches the proven-clean one-shot render path.
    var serveFullFrameCompose: Bool = false
    var discardCollisionOutput: Bool = false
    var linear32IntermediateRequested: Bool = false
    var useLinear32Intermediate: Bool = false
    var traceHDRDirectMode: String = "auto"
    var downsampleArg: Int = 1

    var metricName: String = "schwarzschild"
    var metricArg: Int32 = 0
    // Default renderer remains the established Schwarzschild/BL route.
    // The Cartesian KS candidate is a source-free, terminal-map-only
    // scientific admission path; it changes kernel selection, not Params ABI.
    var geodesicIntegratorName: String = "legacy"
    var ksPrimaryCandidateEnabled: Bool = false
    // Production chart for Kerr razor-thin surface rays (Params.kerrChartMode):
    // 0 = Boyer-Lindquist (legacy), 1 = outgoing Cartesian Kerr-Schild.
    var kerrChartMode: UInt32 = 0
    var spectralEncoding: String = "gfactor_v1"
    var spectralEncodingID: UInt32 = 1

    var camXFactor: Double = 0.0
    var camYFactor: Double = 0.0
    var camZFactor: Double = 0.0
    var fovDeg: Double = 90.0
    var rollDeg: Double = 0.0
    var observerFrameRequested: String = "legacy"
    var observerFrameResolved: String = "static"
    var observerBoostBase: String = "none"
    var observerBetaR: Double = 0.0
    var observerBetaTheta: Double = 0.0
    var observerBetaPhi: Double = 0.0
    var observerOrbitStability: String = "accelerated"
    var observerStateV1: ObserverStateV1 = ObserverStateV1(
        header: SIMD4<UInt32>(1, 128, ObserverFrameMode.staticCoordinate.rawValue,
                             ObserverStateFlags.valid | ObserverStateFlags.boyerLindquist | ObserverStateFlags.legacyDefaultAdapter),
        eventBL: .zero,
        uBL: SIMD4<Float>(1, 0, 0, 0),
        eRightBL: SIMD4<Float>(0, 0, 0, 1),
        eUpBL: SIMD4<Float>(0, 0, -1, 0),
        eBackBL: SIMD4<Float>(0, 1, 0, 0),
        scales: .zero,
        diagnostics: SIMD4<Float>(0, 0, 0, 1)
    )
    var observerWorldlineEnabled: Bool = false
    var observerWorldlineMode: String = "off"
    var observerWorldlineAttitude: String = "none"
    var observerShutterMode: String = "instantaneous"
    var observerSourceTiming: String = "fast-light"
    var observerSlowLightPeriodicFixtureEnabled: Bool = false
    var observerTauOpenSeconds: Double = 0.0
    var observerTauCloseSeconds: Double = 0.0
    var observerAcquisitionEndSeconds: Double = 0.0
    var observerRollingRowDelaySeconds: Double = 0.0
    var observerShutterSamplesPerRow: Int = 1
    var observerWorldlineTransportSteps: Int = 0
    var observerWorldlineTransportValidationSteps: Int = 0
    var observerWorldlineTransportRefinementMax: Double = 0.0
    var observerWorldlineScheduleBytes: Int = 0
    var observerWorldlineMaxBatchBytes: Int = 0
    var observerWorldlineHeaderV1: ObserverWorldlineHeaderV1 = ObserverWorldlineHeaderV1(
        header: .zero, layout: .zero, properTime: .zero, diagnostics: .zero
    )
    var observerWorldlineSamplesV1: [ObserverWorldlineSampleV1] = []
    var observerWorldlineAccelerationsBL: [SIMD4<Double>] = []
    var observerApparentRotationV1: ObserverApparentRotationSummaryV1? = nil
    var observerApparentRotationEventsV1: [ObserverApparentRotationSampleV1] = []
    var observerWorldlineReadbackPath: String = ""
    var observerWorldlineRadianceOutPath: String = ""
    var observerSlowLightReadbackPath: String = ""
    var observerSlowLightReadbackBytes: Int = 0
    // Validation-only Cartesian ingoing Kerr--Schild schedule. This is never
    // bound to the V1 trace buffers or selected by a normal render.
    var ksObserverWorldlineDiagnosticEnabled: Bool = false
    var ksObserverWorldlineReadbackPath: String = ""
    var ksObserverWorldlineHeaderV2: ObserverWorldlineHeaderKSV2 =
        ObserverWorldlineHeaderKSV2(
            header: .zero, layout: .zero, properTime: .zero,
            diagnostics: .zero
        )
    var ksObserverWorldlineSamplesV2: [ObserverWorldlineSampleKSV2] = []
    var ksObserverWorldlineEvidenceV1:
        [KSTimelikeWorldlineHostEvidenceV1] = []
    var ksObserverWorldlineMaxHamiltonianDrift: Double = 0.0
    var ksObserverWorldlineMaxGramDrift: Double = 0.0
    var ksObserverWorldlineMaxOrientationDrift: Double = 0.0
    var ksObserverWorldlineAcceptedSteps: Int = 0
    var ksObserverWorldlineRejectedSteps: Int = 0
    var rcp: Double = 0.0
    var diskHFactor: Double = 0.0
    var maxStepsArg: Int = 0

    var hArg: Double = 0.0
    var spinArg: Double = 0.0
    var kerrSubstepsArg: Int = 0
    var kerrTolArg: Double = 0.0
    var kerrEscapeMultArg: Double = 0.0
    var kerrRadialScaleArg: Double = 0.0
    var kerrAzimuthScaleArg: Double = 0.0
    var kerrImpactScaleArg: Double = 0.0

    var diskFlowTimeArg: Double = 0.0
    // --disk-time-sweep: trace once, then re-compose one frame per entry
    // (fixed camera, mri-eddy only). Empty = ordinary single render.
    var diskTimeSweepTimes: [Double] = []
    var diskTimeSweepDir: String = ""
    var diskTimeSweepStart: Int = 0
    // --video-out: the thin-route sweep pipes its frames (16-bit display
    // values) to ffmpeg as one HEVC 10-bit video instead of per-frame images.
    var videoOutPath: String = ""
    var videoFPS: Double = 30
    var videoCRF: Int = 16
    // --image-bit-depth 16: PNG images carry 16 bits per channel.
    var imageBitDepth: Int = 8
    // --hdr-output pq: 16-bit / video output carries HDR10 (Rec.2020, ST 2084)
    // with SDR white at hdrRefWhite cd/m2, highlights up to hdrPeak.
    var hdrOutputPQ: Bool = false
    var hdrRefWhite: Double = 203
    var hdrPeak: Double = 1000
    var hdrKnee: Double = 0.5
    // KS volume route (docs/realism/27): the sweep traces every frame through
    // renderBHClassicPathCache; batches of diskTimeSweepBatch frames share a
    // path-cache record (BH_PATH_CACHE=0: every frame fresh).
    var volumePathCacheSweep: Bool = false
    var volumePathCacheEnabled: Bool = true
    var volumePathCacheMiB: Int = 2048
    var diskTimeSweepBatch: Int = 8
    // --adaptive-ssaa TAU (docs/realism/28): with --ssaa 2, trace one ray per
    // output pixel and refine flagged pixels to the full 2 x 2 grid
    // (renderBHClassicAdaptive).  0 = off.
    var adaptiveSSAATau: Double = 0
    var diskOrbitalBoostArg: Double = 0.0
    var diskRadialDriftArg: Double = 0.0
    var diskTurbulenceArg: Double = 0.0
    var diskOrbitalBoostInnerArg: Double = 0.0
    var diskOrbitalBoostOuterArg: Double = 0.0
    var diskRadialDriftInnerArg: Double = 0.0
    var diskRadialDriftOuterArg: Double = 0.0
    var diskTurbulenceInnerArg: Double = 0.0
    var diskTurbulenceOuterArg: Double = 0.0
    var diskFlowStepArg: Double = 0.0
    var diskFlowStepsArg: Int = 0

    var diskPhysicsModeID: UInt32 = 0
    var diskPhysicsModeArg: String = "thin"
    var diskModelResolved: String = "flow"
    var diskNoiseModel: UInt32 = 0
    var diskMdotEddArg: Double = 0.0
    var diskRadiativeEfficiencyArg: Double = 0.0
    var diskPlungeFloorArg: Double = 0.0
    var diskThickScaleArg: Double = 0.0
    var diskColorFactorArg: Double = 0.0
    var diskReturningRadArg: Double = 0.0
    var diskPrecisionTextureArg: Double = 0.0
    var diskPrecisionCloudsEnabled: Bool = false
    var diskCloudCoverageArg: Double = 0.0
    var diskCloudOpticalDepthArg: Double = 0.0
    var diskCloudPorosityArg: Double = 0.0
    var diskCloudShadowStrengthArg: Double = 0.0
    var diskReturnBouncesArg: Int = 1
    var diskRTStepsArg: Int = 0
    var diskScatteringAlbedoArg: Double = 0.0

    var diskAtlasEnabled: Bool = false
    var diskAtlasPathArg: String = ""
    var diskAtlasWidth: Int = 1
    var diskAtlasHeight: Int = 1
    var diskAtlasWrapPhi: UInt32 = 1
    /// Validated local-realization-mosaic-v1 atlas (profile 7 only): atlas
    /// mode 3 with footprint-filtered sampling.
    var diskAtlasMosaic: Bool = false
    var diskAtlasTimeMosaic: Bool = false
    var diskAtlasTempScaleArg: Double = 1.0
    var diskAtlasDensityBlendArg: Double = 0.0
    var diskAtlasVrScaleArg: Double = 0.0
    var diskAtlasVphiScaleArg: Double = 0.0
    var diskAtlasRMin: Double = 0.0
    var diskAtlasRMax: Double = 0.0
    var diskAtlasRWarp: Double = 1.0
    var diskAtlasData: Data = Data()
    var diskAtlasStackFrames: [Data] = []
    var diskAtlasStackTimes: [Double] = []
    var uploadedDiskAssetBytes: Int = 0

    var diskVolumeEnabled: Bool = false
    // Analytic spectral volume RT (diskVolumeMode 2): LTE gray transfer
    // through the physical disk medium, no volume data files needed.
    var diskSpectralVolumeEnabled: Bool = false
    var diskVolumeLegacyEnabled: Bool = false
    var diskVolumeGRMHDEnabled: Bool = false
    var diskVolumeThickEnabled: Bool = false
    var diskVolumeFormatArg: UInt32 = 0
    var diskVolumeR: Int = 1
    var diskVolumePhi: Int = 1
    var diskVolumeZ: Int = 1
    var diskVolumeRMin: Double = 1.0
    var diskVolumeRMax: Double = 1.0
    var diskVolumeZMax: Double = 0.35
    var diskVolumeTauScaleArg: Double = 0.0
    var diskVolume0Data: Data = Data()
    var diskVolume1Data: Data = Data()
    var diskVolumePathArg: String = ""
    var diskVol0PathResolved: String = ""
    var diskVol1PathResolved: String = ""
    var grmhdPhysicalUnitsV1: GRMHDPhysicalUnitsV1 = .diagnosticCodeUnitDefault
    var grmhdNativeGridV1: GRMHDNativeGridV1 = .invalid
    var grmhdRuntimeNativePrimitiveSampling: Bool = false
    var grmhdPhysicalUnitsCalibrated: Bool = false
    var grmhdExactPrimitiveVectors: Bool = false
    var grmhdFinitePositiveThetaeField: Bool = false
    var grmhdThetaeMinimum: Double = 0.0
    var grmhdThetaeMaximum: Double = 0.0
    var grmhdPhysicalUnitsSidecarRenderClassification: String = "not-applicable"
    var grmhdPhysicalUnitsSidecarCalibrationScope: String = ""
    var grmhdPhysicalUnitsMetadataSHA256: String = ""
    var grmhdNativeRendererSourceFileCount: Int = 0
    var grmhdNativeRendererSourceAggregateSHA256: String = ""
    var grmhdPhysicalUnitsStatus: String = "not-applicable"
    var grmhdAbsoluteFluxClaimAllowed: Bool = false
    var grmhdUnitsReadbackPath: String = ""
    var grmhdCovariantTransferRequested: String = "auto"
    var grmhdCovariantTransferEnabled: Bool = false
    var grmhdCovariantTransferStatus: String = "auto-off: not resolved"

    var diskNuObsHzArg: Double = 0.0
    var diskGrmhdDensityScaleArg: Double = 0.0
    var diskGrmhdBScaleArg: Double = 0.0
    var diskGrmhdEmissionScaleArg: Double = 0.0
    var diskGrmhdAbsorptionScaleArg: Double = 0.0
    var diskGrmhdVelScaleArg: Double = 0.0
    var diskGrmhdDebugName: String = "off"
    var diskGrmhdDebugID: UInt32 = 0
    var grmhdBranchIsolationName: String = "off"
    var grmhdBranchIsolationID: UInt32 = 0
    var grmhdTransportAlphaScaleArg: Double = 1.0
    var grmhdSmoothEmissionScaleArg: Double = 1.0
    var grmhdCloudEmissionScaleArg: Double = 1.0
    var grmhdSmoothWeightName: String = "constant"
    var grmhdSmoothWeightModeID: UInt32 = 0
    var pcdDensityExpArg: Double = 1.15
    var pcdEmissivityScaleArg: Double = 1.0
    var pcdOpacityScaleArg: Double = 1.0
    var pcdSeedArg: Double = 1729.0
    var pcdStructureScaleArg: Double = 1.0
    var pcdSpiralAmpArg: Double = 0.25
    var pcdSpiralPitchArg: Double = 5.0
    var pcdClumpContrastArg: Double = 0.35
    var pcdHotCrescentArg: Double = 0.35
    var pcdDebugFieldID: UInt32 = 0
    var ksVolumeAspect: Double = 0.0       // KS-VOL-4: kappa_c, 0 = off
    var thinLimbLawMode: UInt32 = 0         // 0 bolometric-linear-v1, 1 grey-eddington-mono-v1
    var ksVolumeColumnNorm: Double = 1.0   // KS-VOL-4: tau0 * w(p, kappa_c)
    var ksVolumeTau0: Double = 0.0         // KS-VOL-4: raw --disk-cloud-optical-depth (ledger)
    var ksVolumeRelief: Double = 0.0       // EXPERIMENTAL: --disk-cloud-relief, surface sigma of ln rho
    var ksVolumeDetail: Double = 0.0       // EXPERIMENTAL: --disk-cloud-detail, smallest density structure in H; 0 = off
    var boxLight: BoxLightV1? = nil        // EXPERIMENTAL: --disk-box-light FILE
    var ksVolumeDetailFilter: Double = 0.0 // EXPERIMENTAL: --disk-detail-filter, rms pixel radius in ray spacings; 0 = off
    var mriEddyPhysicsVersion: Int = 1     // --mri-eddy-physics v1|v2 (profile 8 field and KS volume); 3 = radiation table on the KS volume
    // EXPERIMENTAL: --disk-radiation-table (KS volume medium from a radiative GRMHD table)
    var radiationTablePath: String = ""
    var radiationTableScattering: RadiationScatteringModeV1 = .full
    var radiationTableMeta: RadiationTableMetaV1? = nil
    var diskPolarizedRTEnabled: Bool = false
    var diskPolarizationFracArg: Double = 0.0
    var diskFaradayRotScaleArg: Double = 0.0
    var diskFaradayConvScaleArg: Double = 0.0

    var visibleModeEnabled: Bool = false
    var visibleSamplesArg: Int = 0
    var visibleTeffModelName: String = "parametric"
    var visibleTeffModelID: UInt32 = 0
    var visibleTeffT0Arg: Double = 0.0
    var visibleTeffR0RsArg: Double = 0.0
    var visibleTeffPArg: Double = 0.0
    var visibleBhMassArg: Double = 0.0
    var visibleMdotArg: Double = 0.0
    var visibleRInRsArg: Double = 0.0
    var photosphereRhoThresholdResolved: Double = 0.0
    var visiblePolicyName: String = "physical"
    var visibleExpressiveMode: Bool = false
    var visibleEmissionModelName: String = "blackbody"
    var visibleEmissionModelID: UInt32 = 0
    var visibleSynchAlphaArg: Double = 0.0
    var visibleSynchScaleArg: Double = 1.0
    var visibleKappaArg: Double = 0.0
    var thinPhotosphereEnabled: Bool = false
    var thinRadialTaperEnabled: Bool = true
    var thinHOverRBaseArg: Double = 0.03
    var thinHOverRInnerArg: Double = 0.02
    var thinHOverROuterArg: Double = 0.045
    var thinWeightPowerEmissionArg: Double = 1.0
    var thinWeightPowerAbsorptionArg: Double = 1.0
    var coronaLayerEnabled: Bool = false
    var coronaHOverRArg: Double = 0.12
    var coronaWeightPowerArg: Double = 1.0
    var visibleThermalTransferModeID: UInt32 = 0

    var coolAbsorptionEnabled: Bool = false
    var coolDustToGasArg: Double = 0.0
    var coolDustKappaVArg: Double = 0.0
    var coolDustBetaArg: Double = 0.0
    var coolDustTSubArg: Double = 0.0
    var coolDustTWidthArg: Double = 0.0
    var coolGasKappa0Arg: Double = 0.0
    var coolGasNuSlopeArg: Double = 0.0
    var coolClumpStrengthArg: Double = 0.0

    var rayBundleEnabled: Bool = false
    var rayBundleActive: Bool = false
    var rayBundleJacobianActive: Bool = false
    var rayBundleJacobianStrengthArg: Double = 1.0
    var rayBundleFootprintClampArg: Double = 6.0

    var tileSize: Int = 0
    var traceInFlightOverrideArg: Int = 0

    var composeLook: String = "balanced"
    var composeLookID: UInt32 = 0
    var composeDitherArg: Float = 0.0
    var composeInnerEdgeArg: Float = 1.4
    var composeSpectralStepArg: Float = 5.0
    var composeChunkArg: Int = 160000
    var exposureSamplesArg: Int = 200000
    var exposureArg: Float = -1.0
    var exposureModeName: String = "auto"
    var exposureModeID: UInt32 = 0
    var exposureEVArg: Double = 0.0
    var composePrecisionName: String = "precise"
    var composePrecisionID: UInt32 = 1
    var composeAnalysisMode: UInt32 = 0
    var autoExposureEnabled: Bool = true
    var composeExposureBase: Float = 0.0
    var composeExposure: Float = 0.0
    var preserveHighlightColor: UInt32 = 0

    var presentationModeName: String = "legacy"
    var presentationModeID: UInt32 = 0
    var cameraModelName: String = "legacy"
    var cameraModelID: UInt32 = 0
    var composeCameraModelID: UInt32 = 0
    var cameraProfileName: String = "ideal"
    var cameraProfileID: UInt32 = 0
    var realismProfileName: String = "off"
    var realismProfileID: UInt32 = 0
    var cameraProfileJSONPath: String = ""
    var cameraSceneR: SIMD4<Float> = SIMD4<Float>(1, 0, 0, 0)
    var cameraSceneG: SIMD4<Float> = SIMD4<Float>(0, 1, 0, 0)
    var cameraSceneB: SIMD4<Float> = SIMD4<Float>(0, 0, 1, 0)
    var cameraDisplayR: SIMD4<Float> = SIMD4<Float>(1, 0, 0, 0)
    var cameraDisplayG: SIMD4<Float> = SIMD4<Float>(0, 1, 0, 0)
    var cameraDisplayB: SIMD4<Float> = SIMD4<Float>(0, 0, 1, 0)
    var cameraSensorParams: SIMD4<Float> = SIMD4<Float>(1, 0, 0, 0)
    var cameraNoiseParams: SIMD4<Float> = .zero
    var cameraColorParams: SIMD4<Float> = SIMD4<Float>(1, 0, 0, 0)
    var cameraGlareParams: SIMD4<Float> = SIMD4<Float>(0, 0.08, 2.0, 0.55)
    var cameraFlags: UInt32 = 0
    var cameraPsfSigmaArg: Float = 0.0
    var cameraReadNoiseArg: Float = 0.0
    var cameraShotNoiseArg: Float = 0.0
    var cameraFlareStrengthArg: Float = 0.0
    var cameraBloomStrengthArg: Float = 0.0
    var cameraBloomRadiusArg: Float = 24.0
    /// Physical camera (doc 31, `--look hdr-rich-mist`): lens and sensor on
    /// exposed scene-linear light before the tone curve.
    var physicalCameraEnabled = false
    /// `--look cinema-film` (doc 32): wide-latitude sensor and camera meter.
    var physicalCameraFilm = false
    var physicalCameraMist: Double = 0.10
    /// Neutral density filter of `--exposure-mode photographic` (doc 33), stops.
    var physicalCameraND: Double = 0
    var physicalCameraNoise = true
    var cameraFNumberArg: Float = 8.0
    var cameraISOArg: Float = 100.0
    var cameraShutterSecondsArg: Float = 1.0 / 60.0
    var photographicExposureScale: Float = 0.0
    var photographicCalibrationName: String = "photometric"
    var cameraLuminanceScaleArg: Double = 1.0
    var photometricSaturationLuminance: Double = 0.0
    var motionBlurSamplesArg: Int = 1
    var motionBlurTimeLapseArg: Double = 1.0
    var shutterFlowTimeSpan: Double = 0.0
    // Sub-pixel-jitter temporal anti-aliasing. 1 = off (single centered ray,
    // byte-identical to legacy). N>1 traces N jittered passes and averages the
    // linear HDR radiance before tone mapping. Requires the HDR intermediate path.
    var taaSamplesArg: Int = 1
    var eyePhotometricEnabled: Bool = false
    var eyeNDArg: Double = -1.0
    var eyeAdaptationArg: Double = -1.0
    var eyeTargetLuminanceArg: Double = 8000.0
    var eyeWhiteMultipleArg: Double = 8.0
    var cameraPhotonNoiseEnabled: Bool = false
    var cameraPhotonParams: SIMD4<Float> = .zero
    var cameraDiffractionParams: SIMD4<Float> = .zero
    var composeCameraPsfSigmaArg: Float = 0.0
    var composeCameraReadNoiseArg: Float = 0.0
    var composeCameraShotNoiseArg: Float = 0.0
    var composeCameraFlareStrengthArg: Float = 0.0

    var backgroundModeName: String = "off"
    var backgroundModeID: UInt32 = 0
    var backgroundStarDensityArg: Float = 0.0
    var backgroundStarStrengthArg: Float = 0.0
    var backgroundNebulaStrengthArg: Float = 0.0
    // Catalog starfield (sky-star-catalog-v1 .bin, interpreter only); empty
    // keeps the hash starfield. Gain = display-like integrated flux of a
    // V = 0 star at --bg-star-strength 1.
    var skyCatalogPath: String = ""
    var skyCatalogGainArg: Float = 0.0

    var c: Double = 0.0
    var G: Double = 0.0
    var k: Double = 0.0
    var M: Double = 0.0
    var rsD: Double = 0.0
    var reD: Double = 0.0
    var heD: Double = 0.0
    var visibleTeffR0Meters: Double = 0.0
    var visibleRInMeters: Double = 0.0
    var diskInnerRadiusCompose: Double = 0.0
    var diskHorizonRadiusCompose: Double = 0.0
    var camPos: SIMD3<Float> = .zero
    var z: SIMD3<Float> = .zero
    var planeX: SIMD3<Float> = .zero
    var planeY: SIMD3<Float> = .zero
    var d: Float = 0.0

    var renderConfigLine: String = ""
    var grmhdConfigLine: String = ""
    var visibleConfigLine: String = ""

    // Host-only scientific admission evidence. This deliberately stays out of
    // PackedParams so the GPU ABI and physical inputs remain unchanged.
    var scientificAdmission: ScientificAdmissionMetadata = .notRequested
    // SCI-OUT-STAGE-1 is also host-only and intentionally excluded from the
    // resolved-config claim vector. It changes custody paths, never physics,
    // requested path identity, or PackedParams.
    var scientificOutputTransaction: ScientificOutputTransaction? = nil
}
