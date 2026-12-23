import Foundation
import CryptoKit
import Darwin

#if PREVIEW_FAST_MATH
let compiledMetalMathMode = "fast-preview-non-scientific"
#else
let compiledMetalMathMode = "safe-precise"
#endif

struct RenderMeta: Codable {
    var version: String
    var metalMathMode: String
    var metalLibraryPath: String
    var metalLibrarySHA256: String
    var metalLibraryLoadPolicy: String
    var productPairPolicy: String
    var productPairManifestSHA256: String
    var rendererSourceFileCount: Int
    var rendererSourceAggregateSHA256: String
    var scienceCertificationRequested: Bool
    var scienceCertification: String
    var sciencePreRenderAdmissionStatus: String
    var scienceCompletionClaim: String
    var scienceClaimProfile: String
    var scienceScopedAllowedClaim: String
    var scienceSourceRadialWindow: String
    var scienceEmissionAngularLaw: String
    var scienceLedgerPath: String
    var scienceLedgerSHA256: String
    var scienceSignaturePath: String
    var scienceSignatureSHA256: String
    var scienceSignatureSchema: String
    var scienceSignatureAlgorithm: String
    var scienceSignatureKeyID: String
    var scienceProductPairManifestSHA256: String
    var scienceExecutableSHA256: String
    var scienceMetalLibrarySHA256: String
    var scienceRendererSourceFileCount: Int
    var scienceRendererSourceAggregateSHA256: String
    var scienceResolvedConfigSchema: String
    var scienceResolvedConfigSHA256: String
    var sciencePackedParamsSchema: String
    var sciencePackedParamsFieldCount: Int
    var sciencePackedParamsCanonicalSHA256: String
    var scienceEvidenceCount: Int
    var scienceFullRendererPromotion: Bool
    var scienceWholeRendererPromotionAllowed: Bool
    var metalFunctionConstantMetric: Int32
    var metalFunctionConstantVisibleMode: UInt32
    var metalFunctionConstantTraceDebugOff: UInt32
    var metalFunctionConstantGRMHDWeightMode: UInt32
    var metalFunctionConstantVisibleEmissionMode: UInt32
    var metalFunctionConstantCovariantGRMHDRT: UInt32
    var metalFunctionConstantKerrChart: UInt32
    var mriEddyModeTable: Bool   // docs/realism/26: per-frame mode table in the KS volume march
    var metalCollisionTraceKernelName: String
    var metalLinearTraceKernelName: String
    var metalTraceExecutionKernelName: String
    var geodesicIntegrator: String
    var ksPrimaryCandidateEnabled: Bool
    var ksPrimaryCandidateCoordinateChart: String
    var ksPrimaryCandidateDiagnosticSchema: String
    var ksPrimaryCandidateEffectiveRelativeTolerance: Double
    var ksPrimaryCandidateHamiltonianCap: Double
    var ksPrimaryCandidateKillingCap: Double
    var ksPrimaryCandidateKillingTensorCap: Double
    var ksPrimaryCandidateExactInitialCanonicalStateReadback: Bool
    var ksPrimaryCandidateEventRadiusToleranceM: Double
    var ksPrimaryCandidateEventScanIntervals: Int
    var ksPrimaryCandidateEventBisectionIterations: Int
    var ksPrimaryCandidateEventCertificateScope: String
    var ksPrimaryCandidateEventCertificateEnabledMask: Int
    var ksPrimaryCandidateEventCertificateFastNoEventProof: String
    var ksPrimaryCandidateEventCertificateFallback: String
    var ksPrimaryCandidateEventCertificateConstantStorage: Bool
    var ksPrimaryCandidateEventCertificateTargetDepth: Int
    var ksPrimaryCandidateEventCertificateMaximumDepth: Int
    var ksPrimaryCandidateEventCertificateNodeBudget: Int
    var ksPrimaryCandidateEventCertificateStackBudget: Int
    var ksPrimaryCandidateEventDirectRefinementIterations: Int
    var ksPrimaryCandidateMinimumStepM: Double
    var ksPrimaryCandidateMaximumStepM: Double
    var ksPrimaryCandidateTargetAcceptedStepLimit: Int
    var ksPrimaryCandidateAttemptBudget: Int
    var ksPrimaryCandidateKillingDriftNormalization: String
    var ksPrimaryCandidateKillingTensorDriftNormalization: String
    var ksPrimaryCandidateFailureDiagnosticEncoding: String
    var ksPrimaryCandidateEventPolicy: String
    var ksPrimaryCandidateScientificPromotionAllowed: Bool
    var spectralEncoding: String
    var gFactorEncoding: String
    var collisionTemperatureEncoding: String
    var collisionTemperatureModel: String
    var emissionAngleEncoding: String
    var emissionAngleRoundoffEncoding: String
    var thinSurfaceGeometry: String
    var diskModel: String
    var bridgeCoordinateFrame: String
    var bridgeFields: [String]
    var width: Int
    var height: Int
    var preset: String
    var rcp: Double
    var h: Double
    var maxSteps: Int
    var camX: Double
    var camY: Double
    var camZ: Double
    var fov: Double
    var roll: Double
    var observerFrameRequested: String
    var observerFrameResolved: String
    var observerBoostBase: String
    var observerBetaR: Double
    var observerBetaTheta: Double
    var observerBetaPhi: Double
    var observerOrbitStability: String
    var observerEventBL: [Double]
    var observerFourVelocityBL: [Double]
    var observerTetradRightBL: [Double]
    var observerTetradUpBL: [Double]
    var observerTetradBackBL: [Double]
    var observerUNormResidual: Double
    var observerHandedness: Double
    var observerMassSolar: Double
    var observerSpinScale: Double
    var observerRgMeters: Double
    var observerTgSeconds: Double
    var observerABI: String
    var rayCanonicalNormalization: String
    var observerRayDiagnosticEncoding: String
    var kerrTerminalInvariantEncoding: String
    var observerWorldlineEnabled: Bool
    var observerWorldlineMode: String
    var observerWorldlineAttitude: String
    var observerShutterMode: String
    var observerSourceTiming: String
    var observerTauOpenSeconds: Double
    var observerTauCloseSeconds: Double
    var observerAcquisitionEndSeconds: Double
    var observerRollingRowDelaySeconds: Double
    var observerShutterSamplesPerRow: Int
    var observerWorldlineEventCount: Int
    var observerWorldlineTransportSteps: Int
    var observerWorldlineTransportValidationSteps: Int
    var observerWorldlineTransportRefinementMax: Double
    var observerWorldlineTransportScheme: String
    var observerWorldlineScheduleBytes: Int
    var observerWorldlineMaxBatchBytes: Int
    var observerWorldlineMaxUNormResidual: Double
    var observerWorldlineMaxGramResidual: Double
    var observerWorldlineMaxOrientationDrift: Double
    var observerWorldlineMaxPackedGramResidual: Double
    var observerWorldlineABI: String
    var observerPrimaryRayRetracePerShutterEvent: Bool
    var observerSourceFrozenAcrossShutter: Bool
    var observerApparentRotation: ObserverApparentRotationSummaryV1?
    var rayTerminalCounts: [String: UInt64]
    var rayTerminalExpectedRays: UInt64
    var rayTerminalConsistencyFailures: UInt64
    var rayTerminalLedgerComplete: Bool
    var rayTerminalDiagnosticExemption: String
    var rayTerminalAccountingScope: String
    var rayTerminalInvalidStateSemantics: String
    var observerWorldlineTerminalCounts: [String: UInt64]
    var observerWorldlineTerminalLedgerComplete: Bool
    var observerWorldlineWarmServeAllowed: Bool
    var observerWorldlineRawRadiancePath: String
    var observerWorldlineRawRadianceEncoding: String
    var observerSlowLightClaimAllowed: Bool
    var observerSlowLightEmissionTimeEncoding: String
    var observerSlowLightPeriodicFixtureEnabled: Bool
    var observerSlowLightPeriodicFixturePeriodM: Double
    var observerSlowLightPeriodicFixtureEpsilon: Double
    var observerDynamicSourceSlowLightExercised: Bool
    var observerSlowLightReadbackPath: String
    var observerSlowLightReadbackSchema: String
    var observerSlowLightReadbackStrideBytes: Int
    var observerSlowLightReadbackSHA256: String
    var observerSlowLightCoordinateTimeUnit: String
    var observerSlowLightScientificPromotionAllowed: Bool
    var diskH: Double
    var metric: String
    var spin: Double
    var kerrTol: Double
    var kerrHorizonPaddingEpsilon: Double
    var kerrCaptureExcisionProductionDefaultFactor: Double
    var kerrCaptureExcisionProductionPolicy: String
    var kerrEscapeMult: Double
    var kerrChart: String
    var kerrSubsteps: Int
    var kerrRadialScale: Double
    var kerrAzimuthScale: Double
    var kerrImpactScale: Double
    var diskFlowTime: Double
    var diskOrbitalBoost: Double
    var diskRadialDrift: Double
    var diskTurbulence: Double
    var diskOrbitalBoostInner: Double
    var diskOrbitalBoostOuter: Double
    var diskRadialDriftInner: Double
    var diskRadialDriftOuter: Double
    var diskTurbulenceInner: Double
    var diskTurbulenceOuter: Double
    var diskFlowStep: Double
    var diskFlowSteps: Int
    var diskMdotEdd: Double
    var diskRadiativeEfficiency: Double
    var diskPhysicsModeID: UInt32
    var metalFunctionConstantPhysicsMode: UInt32
    var diskPhysicsImplementationID: String
    var diskPhysicsMode: String
    var diskPlungeFloor: Double
    var diskThickScale: Double
    var diskColorFactor: Double
    var diskReturningRad: Double
    var diskPrecisionTexture: Double
    var diskPrecisionClouds: Bool
    var diskCloudCoverage: Double
    var diskCloudOpticalDepth: Double
    var diskCloudPorosity: Double
    var diskCloudShadowStrength: Double
    var diskReturnBounces: Int
    var diskRTSteps: Int
    var diskScatteringAlbedo: Double
    var diskVolumeEnabled: Bool
    var diskVolumeFormat: String
    var diskVolumePath: String
    var diskVol0Path: String
    var diskVol1Path: String
    var diskVolumeR: Int
    var diskVolumePhi: Int
    var diskVolumeZ: Int
    var diskVolumeRNormMin: Double
    var diskVolumeRNormMax: Double
    var diskVolumeZNormMax: Double
    var diskVolumeTauScale: Double
    var grmhdPhysicalUnitsCalibrated: Bool
    var grmhdExactPrimitiveVectors: Bool
    var grmhdFinitePositiveThetaeField: Bool
    var grmhdThetaeMinimum: Double
    var grmhdThetaeMaximum: Double
    var grmhdPhysicalUnitsSidecarRole: String
    var grmhdPhysicalUnitsSidecarRenderClassification: String
    var grmhdPhysicalUnitsSidecarCalibrationScope: String
    var grmhdPhysicalUnitsStatus: String
    var grmhdPhysicalUnitsMetadataSHA256: String
    var grmhdPhysicalUnitsABI: String
    var grmhdAbsoluteFluxClaimAllowed: Bool
    var grmhdCovariantTransferRequested: String
    var grmhdCovariantTransferEnabled: Bool
    var grmhdCovariantTransferStatus: String
    var grmhdCovariantRuntimeContract: String
    var grmhdCovariantCoefficientModel: String
    var grmhdCovariantCoefficientApplicability: String
    var grmhdCovariantThetaeDomain: String
    var grmhdCovariantFrequencyDomain: String
    var grmhdCovariantNuCriticalDefinition: String
    var grmhdCovariantPinnedEvaluationFrequency: String
    var grmhdCovariantCoefficientExclusionBehavior: String
    var grmhdCovariantAnalyticExactZeroBoundary: String
    var grmhdCovariantMagnetizationPolicy: String
    var grmhdCovariantExclusionDebugViews: String
    var grmhdCovariantInvariantDenseDebugViews: String
    var grmhdCovariantCoefficientUnits: String
    var grmhdCovariantFrequencySemantics: String
    var grmhdCovariantTransferPrecision: String
    var grmhdCovariantObserverScope: String
    var grmhdFullSnapshotPaperGradeClaimAllowed: Bool
    var diskNuObsHz: Double
    var diskGrmhdDensityScale: Double
    var diskGrmhdBScale: Double
    var diskGrmhdEmissionScale: Double
    var diskGrmhdAbsorptionScale: Double
    var diskGrmhdVelScale: Double
    var diskGrmhdDebug: String
    var visibleMode: Bool
    var visibleSamples: Int
    var visibleTeffModel: String
    var visibleTeffT0: Double
    var visibleTeffR0Rs: Double
    var visibleTeffP: Double
    var visibleBhMass: Double
    var visibleMdot: Double
    var visibleRInRs: Double
    var visiblePhotosphereRhoThreshold: Double
    var visiblePolicy: String
    var visibleEmissionModel: String
    var visibleSynchAlpha: Double
    var exposureMode: String
    var exposureEV: Double
    var diskAtlasEnabled: Bool
    var diskAtlasPath: String
    var diskAtlasWidth: Int
    var diskAtlasHeight: Int
    var diskAtlasTempScale: Double
    var diskAtlasDensityBlend: Double
    var diskAtlasVrScale: Double
    var diskAtlasVphiScale: Double
    var diskAtlasRNormMin: Double
    var diskAtlasRNormMax: Double
    var diskAtlasRNormWarp: Double
    var rayBundleSSAA: Bool
    var rayBundleJacobian: Bool
    var tileSize: Int
    var composeGPU: Bool
    var downsample: Int
    var outputWidth: Int
    var outputHeight: Int
    var exposure: Double
    var look: String
    var presentationMode: String
    var cameraModel: String
    var cameraProfile: String
    var cameraProfileJSON: String
    var realismProfile: String
    var intrinsicSourceContract: String
    var proceduralDiskTurbulenceEnabled: Bool
    var proceduralPrecisionTextureEnabled: Bool
    var proceduralCloudEnabled: Bool
    var proceduralPCDEnabled: Bool
    var phenomenologicalAtlasHotSkinEnabled: Bool
    var cameraPsfSigmaPx: Double
    var cameraReadNoise: Double
    var cameraShotNoise: Double
    var cameraFlareStrength: Double
    var cameraFNumber: Double
    var cameraISO: Double
    var cameraShutterSeconds: Double
    var photographicExposureScale: Double
    var photographicCalibration: String
    var cameraLuminanceScale: Double
    var photometricSaturationLuminance: Double
    var motionBlurSamples: Int
    var motionBlurTimeLapse: Double
    var shutterFlowTimeSpan: Double
    var backgroundMode: String
    var backgroundStarDensity: Double
    var backgroundStarStrength: Double
    var backgroundNebulaStrength: Double
    var collisionStride: Int
    // EXPERIMENTAL (exp/mri-eddy-calibrated-v2): science vs declared-look
    // ledger of the volume cloud route; nil (omitted) on every other route.
    var mriEddyVolumeLedger: MriEddyVolumeLedgerV2? = nil
    // EXPERIMENTAL (exp/super-eddington-scattering): simulation table and
    // scattering choices of --disk-radiation-table; nil (omitted) otherwise.
    var radiationTableLedger: RadiationTableLedgerV1? = nil
    // HERO-1 H-L4: layer statement of the thin mri-eddy source (profile 8,
    // thin route); nil (omitted) on every other route.
    var thinSourceLayerLedger: ThinSourceLayerLedgerV1? = nil
    // Thin-body visible limb law actually packed for the GPU
    // (--thin-limb-law, or the source-model default of run_pipeline.sh).
    var thinLimbLaw: String? = nil
}

struct ExposureDiagnostics: Codable {
    var version: String
    var layer: String
    var imagePath: String
    var width: Int
    var height: Int
    var presentationMode: String
    var look: String
    var cameraModel: String
    var cameraProfile: String
    var realismProfile: String
    var autoExposure: Bool
    var exposureMode: String
    var exposureEV: Double
    var cameraFNumber: Double
    var cameraISO: Double
    var cameraShutterSeconds: Double
    var cameraReadNoise: Double
    var cameraShotNoise: Double
    var photographicExposureScale: Double?
    var photographicCalibration: String?
    var cameraLuminanceScale: Double?
    var photometricSaturationLuminance: Double?
    var baseExposure: Double?
    var resolvedExposure: Double?
    var solveMode: String
    var targetWhite: Double?
    var highQuantile: Double?
    var pHigh: Double?
    var midQuantile: Double?
    var targetMid: Double?
    var pMid: Double?
    var maxExposureBoost: Double?
    var pFloor: Double?
    var p50: Double?
    var highExposureCandidate: Double?
    var midExposureCandidate: Double?
    var resolvedExposureEV: Double?
    var effectiveMidBoost: Double?
    var maxMidBoost: Double?
    var exposureDriver: String?
    var exposedP50: Double?
    var exposedPHigh: Double?
    var exposedPMid: Double?
    var pHighOverP50: Double?
    var pHighStopsOverP50: Double?
    var pMidOverP50: Double?
    var pMidStopsOverP50: Double?
    var luminanceSamples: UInt32?
    var luminanceLogMin: Double?
    var luminanceLogMax: Double?
    var luminanceHistogramMin: Double?
    var luminanceHistogramMax: Double?
    var cloudQ10: Double?
    var cloudQ90: Double?
    var cloudSamples: UInt32?
    // HERO-1 H-F4: the glare and background values this compose applied
    // (declared presentation choices, interpreter only).
    var presentationLayers: ExposurePresentationLayersV1? = nil
}

struct ExposurePresentationLayersV1: Codable {
    var version: String = "interpreter-presentation-layers-v1"
    var glarePsfSigmaPx: Double
    var glareFlareStrength: Double
    var glareReadNoise: Double
    var glareShotNoise: Double
    // (strength, spike count, rotation rad, core scale px); all zero = off.
    var diffraction: [Double]
    var backgroundMode: String
    var backgroundStarDensity: Double
    var backgroundStarStrength: Double
    var backgroundNebulaStrength: Double

    init(config: ResolvedRenderConfig) {
        glarePsfSigmaPx = Double(config.composeCameraPsfSigmaArg)
        glareFlareStrength = Double(config.composeCameraFlareStrengthArg)
        glareReadNoise = Double(config.composeCameraReadNoiseArg)
        glareShotNoise = Double(config.composeCameraShotNoiseArg)
        let d = config.cameraDiffractionParams
        diffraction = [Double(d.x), Double(d.y), Double(d.z), Double(d.w)]
        backgroundMode = config.backgroundModeName
        backgroundStarDensity = Double(config.backgroundStarDensityArg)
        backgroundStarStrength = Double(config.backgroundStarStrengthArg)
        backgroundNebulaStrength = Double(config.backgroundNebulaStrengthArg)
    }
}

// SCIENTIFIC_PERSISTED_ARTIFACT_SCANNER_BEGIN
private struct ScientificCollisionSemanticScanV1 {
    let recordCount: UInt64
    let hitCount: UInt64
    let terminalCounts: [String: UInt64]
    let hitMask: [UInt8]
    let sha256: String
    let blockers: [String]
}

private struct ScientificHDR32SemanticScanV1 {
    let pixelCount: UInt64
    let finitePixelCount: UInt64
    let sha256: String
    let blockers: [String]
}

private enum ScientificPersistedArtifactScanner {
    private static let terminalNames = [
        "unset", "diskHit", "horizonCapture", "outerEscape",
        "invalidState", "stepLimit", "adaptiveRejectLimit",
    ]

    private static func scanError(
        _ code: Int,
        _ message: String
    ) -> NSError {
        NSError(
            domain: "Blackhole.ScientificPersistedArtifactScanner",
            code: code,
            userInfo: [NSLocalizedDescriptionKey: message]
        )
    }

    private static func preadExactly(
        descriptor: Int32,
        into buffer: UnsafeMutableRawBufferPointer,
        atOffset offset: UInt64
    ) throws {
        guard descriptor >= 0,
              offset <= UInt64(Int64.max),
              buffer.count <= Int.max - Int(offset) else {
            throw scanError(1, "scientific semantic read range is invalid")
        }
        var completed = 0
        while completed < buffer.count {
            let count = Darwin.pread(
                descriptor,
                buffer.baseAddress?.advanced(by: completed),
                buffer.count - completed,
                off_t(offset + UInt64(completed))
            )
            if count < 0, errno == EINTR {
                continue
            }
            guard count > 0 else {
                throw scanError(
                    2,
                    "scientific semantic read was truncated or failed"
                )
            }
            completed += count
        }
    }

    static func scanCollision64(
        descriptor: Int32,
        pixelCount: Int,
        expectedSHA256: String,
        expectedTerminalCounts: [String: UInt64]
    ) throws -> ScientificCollisionSemanticScanV1 {
        guard pixelCount > 0 else {
            throw scanError(3, "collision64 semantic scan is empty")
        }
        let zero = CollisionInfo(
            hit: 0,
            ct: 0,
            T: 0,
            terminalStatus: 0,
            v_disk: .zero,
            direct_world: .zero,
            noise: 0,
            emit_r_norm: 0,
            emit_phi: 0,
            emit_z_norm: 0
        )
        var terminalCounts = Dictionary(
            uniqueKeysWithValues: terminalNames.map { ($0, UInt64(0)) }
        )
        var hitMask = [UInt8](repeating: 0, count: pixelCount)
        var hitCount: UInt64 = 0
        var invalidHitEncoding = false
        var invalidTerminalStatus = false
        var invalidTerminalHitSemantics = false
        var hasher = SHA256()
        let recordsPerChunk = 4096
        var firstRecord = 0
        while firstRecord < pixelCount {
            let count = min(recordsPerChunk, pixelCount - firstRecord)
            var records = [CollisionInfo](repeating: zero, count: count)
            let byteOffset = UInt64(firstRecord) *
                UInt64(MemoryLayout<CollisionInfo>.stride)
            try records.withUnsafeMutableBytes { raw in
                try preadExactly(
                    descriptor: descriptor,
                    into: raw,
                    atOffset: byteOffset
                )
            }
            records.withUnsafeBytes { raw in
                if let baseAddress = raw.baseAddress {
                    hasher.update(
                        data: Data(
                            bytes: baseAddress,
                            count: raw.count
                        )
                    )
                }
            }
            for (localIndex, record) in records.enumerated() {
                let pixelIndex = firstRecord + localIndex
                let hit: Bool
                switch record.hit {
                case 0:
                    hit = false
                case 1:
                    hit = true
                    hitMask[pixelIndex] = 1
                    hitCount += 1
                default:
                    hit = false
                    invalidHitEncoding = true
                }

                guard record.terminalStatus <
                        UInt32(terminalNames.count) else {
                    invalidTerminalStatus = true
                    continue
                }
                guard let status = RayTerminalStatus(
                    rawValue: record.terminalStatus
                ) else {
                    invalidTerminalStatus = true
                    continue
                }
                terminalCounts[
                    terminalNames[Int(record.terminalStatus)],
                    default: 0
                ] += 1
                let semanticsValid: Bool
                switch status {
                case .diskHit:
                    semanticsValid = hit
                case .horizonCapture, .outerEscape:
                    // Keep parity with the host terminal ledger. A future
                    // admitted volume-transfer claim may retain radiance while
                    // preserving its radial terminal class.
                    semanticsValid = true
                case .unset, .invalidState, .stepLimit,
                     .adaptiveRejectLimit:
                    semanticsValid = !hit
                }
                if !semanticsValid {
                    invalidTerminalHitSemantics = true
                }
            }
            firstRecord += count
        }
        let digest = hasher.finalize().map {
            String(format: "%02x", $0)
        }.joined()
        var blockers = [String]()
        if invalidHitEncoding {
            blockers.append("COLLISION64_HIT_ENCODING_INVALID")
        }
        if invalidTerminalStatus {
            blockers.append("COLLISION64_TERMINAL_STATUS_INVALID")
        }
        if invalidTerminalHitSemantics {
            blockers.append(
                "COLLISION64_TERMINAL_HIT_SEMANTICS_INVALID"
            )
        }
        if terminalCounts != expectedTerminalCounts {
            blockers.append("COLLISION64_TERMINAL_LEDGER_MISMATCH")
        }
        if digest != expectedSHA256 {
            blockers.append("COLLISION64_DESCRIPTOR_DIGEST_MISMATCH")
        }
        return ScientificCollisionSemanticScanV1(
            recordCount: UInt64(pixelCount),
            hitCount: hitCount,
            terminalCounts: terminalCounts,
            hitMask: hitMask,
            sha256: digest,
            blockers: blockers
        )
    }

    static func scanHDR32(
        descriptor: Int32,
        pixelCount: Int,
        collisionHitMask: [UInt8]?,
        expectedSHA256: String
    ) throws -> ScientificHDR32SemanticScanV1 {
        guard pixelCount > 0 else {
            throw scanError(
                4,
                "HDR32 semantic scan is empty"
            )
        }
        let hasCollisionCoherence =
            collisionHitMask?.count == pixelCount
        var finitePixelCount: UInt64 = 0
        var nonfiniteComponent = false
        var negativeRadiance = false
        var invalidAuxiliaryChannel = false
        var nonzeroBackgroundRadiance = false
        var hasher = SHA256()
        let pixelsPerChunk = 16_384
        var firstPixel = 0
        while firstPixel < pixelCount {
            let count = min(pixelsPerChunk, pixelCount - firstPixel)
            var pixels = [SIMD4<Float>](repeating: .zero, count: count)
            let byteOffset = UInt64(firstPixel) *
                UInt64(MemoryLayout<SIMD4<Float>>.stride)
            try pixels.withUnsafeMutableBytes { raw in
                try preadExactly(
                    descriptor: descriptor,
                    into: raw,
                    atOffset: byteOffset
                )
            }
            pixels.withUnsafeBytes { raw in
                if let baseAddress = raw.baseAddress {
                    hasher.update(
                        data: Data(
                            bytes: baseAddress,
                            count: raw.count
                        )
                    )
                }
            }
            for (localIndex, pixel) in pixels.enumerated() {
                let componentsFinite =
                    pixel.x.isFinite && pixel.y.isFinite &&
                    pixel.z.isFinite && pixel.w.isFinite
                if componentsFinite {
                    finitePixelCount += 1
                } else {
                    nonfiniteComponent = true
                    continue
                }
                if pixel.x < 0 || pixel.y < 0 || pixel.z < 0 {
                    negativeRadiance = true
                }
                if hasCollisionCoherence,
                   let collisionHitMask {
                    let hit =
                        collisionHitMask[firstPixel + localIndex] != 0
                    let expectedAuxiliary: Float = hit ? 2.0 : -2.0
                    if pixel.w != expectedAuxiliary {
                        invalidAuxiliaryChannel = true
                    }
                    if !hit &&
                        (pixel.x != 0 || pixel.y != 0 || pixel.z != 0) {
                        // The only admitted claim has background=off. Non-hit
                        // radiance must therefore be exact zero before camera
                        // or display interpretation.
                        nonzeroBackgroundRadiance = true
                    }
                }
            }
            firstPixel += count
        }
        let digest = hasher.finalize().map {
            String(format: "%02x", $0)
        }.joined()
        var blockers = [String]()
        if nonfiniteComponent {
            blockers.append("HDR32_NONFINITE_COMPONENT")
        }
        if negativeRadiance {
            blockers.append("HDR32_NEGATIVE_RADIANCE")
        }
        if invalidAuxiliaryChannel {
            blockers.append("HDR32_AUXILIARY_CHANNEL_SEMANTICS_INVALID")
        }
        if nonzeroBackgroundRadiance {
            blockers.append("HDR32_BACKGROUND_RADIANCE_NONZERO")
        }
        if !hasCollisionCoherence {
            blockers.append("HDR32_COLLISION_COHERENCE_UNAVAILABLE")
        }
        if digest != expectedSHA256 {
            blockers.append("HDR32_DESCRIPTOR_DIGEST_MISMATCH")
        }
        return ScientificHDR32SemanticScanV1(
            pixelCount: UInt64(pixelCount),
            finitePixelCount: finitePixelCount,
            sha256: digest,
            blockers: blockers
        )
    }
}
// SCIENTIFIC_PERSISTED_ARTIFACT_SCANNER_END

private struct ScientificPersistedArtifactSemanticValidationV1: Codable {
    let schema: String
    let status: String
    let descriptorAuthority: String
    let collisionRecordCount: UInt64
    let collisionHitCount: UInt64
    let collisionTerminalCounts: [String: UInt64]
    let collisionSHA256: String
    let hdr32PixelCount: UInt64
    let hdr32FinitePixelCount: UInt64
    let hdr32SHA256: String
    let hdr32ChannelSemantics: String
}

private struct ScientificRenderResultV2: Codable {
    var schema: String
    var status: String
    var outputTransactionSchema: String
    var runBindingID: String
    var attemptID: String
    var requestedOutputs: ScientificRequestedOutputPaths
    var executionOutputs: ScientificExecutionOutputPaths
    var quarantineSchema: String
    var quarantineStatus: String
    var quarantineRunID: String
    var resultSidecarPath: String
    var claimProfile: String
    var scopedAllowedClaim: String
    var sourceRadialWindow: String
    var emissionAngularLaw: String
    var preRenderAdmissionStatus: String
    var admissionLedgerSHA256: String
    var admissionSignatureSHA256: String
    var productPairManifestSHA256: String
    var executableSHA256: String
    var metalLibrarySHA256: String
    var rendererSourceFileCount: Int
    var rendererSourceAggregateSHA256: String
    var resolvedConfigSchema: String
    var resolvedConfigSHA256: String
    var packedParamsSchema: String
    var packedParamsFieldCount: Int
    var packedParamsCanonicalSHA256: String
    var collision64: ScientificQuarantinedArtifactRecord
    var hdr32: ScientificQuarantinedArtifactRecord
    var image: ScientificQuarantinedArtifactRecord
    var collisionMetadata: ScientificQuarantinedArtifactRecord
    var hdr32Metadata: ScientificQuarantinedArtifactRecord
    var physicsMetadata: ScientificQuarantinedArtifactRecord
    var exposureDiagnostics: ScientificQuarantinedArtifactRecord
    var terminalCounts: [String: UInt64]
    var terminalExpectedRays: UInt64
    var terminalConsistencyFailures: UInt64
    var terminalLedgerComplete: Bool
    var terminalInvalidStateSemantics: String
    var persistedArtifactSemanticValidation:
        ScientificPersistedArtifactSemanticValidationV1
    var runtimeInvariantSummaryStatus: String
    var resultSealStatus: String
    var blockers: [String]
    var aliasesPublished: Bool
    var resultSigned: Bool
    var fullRendererPromotion: Bool
    var wholeRendererPromotionAllowed: Bool
}

enum RenderOutputs {
    private static func writeScientificRenderResult(
        meta: RenderMeta,
        config: ResolvedRenderConfig,
        outPath: String,
        imageOutPath: String,
        linear32OutPath: String,
        collisionMetadataPath: String,
        requestedCollisionMetadataPath: String,
        hdr32MetadataPath: String,
        requestedHDR32MetadataPath: String,
        expectedCollisionBytes: Int,
        expectedHDR32Bytes: Int
    ) throws {
        guard meta.scienceCertificationRequested else { return }
        var blockers = [String]()
        if meta.sciencePreRenderAdmissionStatus != "ADMITTED-SCOPED" {
            blockers.append("PRE_RENDER_ADMISSION_NOT_ADMITTED_SCOPED")
        }
        // SCI-OUT-STAGE-1 writes into private staging from the first byte.
        // Keep the legacy quarantine as an emergency compatibility fallback
        // only; a normally admitted paper-grade run never writes an ordinary
        // output that would need to be moved after the fact.
        let transaction = config.scientificOutputTransaction
        let quarantine: ScientificOutputQuarantineOutcome
        if let transaction {
            let inventory = try transaction.inventory(
                artifacts: [
                    ScientificStagedArtifact(
                        label: "collision64",
                        requestedPath: config.outPath,
                        executionPath: outPath
                    ),
                    ScientificStagedArtifact(
                        label: "hdr32",
                        requestedPath: config.linear32OutPath,
                        executionPath: linear32OutPath
                    ),
                    ScientificStagedArtifact(
                        label: "image",
                        requestedPath: config.imageOutPath,
                        executionPath: imageOutPath
                    ),
                    ScientificStagedArtifact(
                        label: "collisionMetadata",
                        requestedPath: requestedCollisionMetadataPath,
                        executionPath: collisionMetadataPath
                    ),
                    ScientificStagedArtifact(
                        label: "hdr32Metadata",
                        requestedPath: requestedHDR32MetadataPath,
                        executionPath: hdr32MetadataPath
                    ),
                    ScientificStagedArtifact(
                        label: "exposureDiagnostics",
                        requestedPath:
                            config.imageOutPath +
                            ".exposure_debug.json",
                        executionPath:
                            imageOutPath + ".exposure_debug.json"
                    ),
                ]
            )
            quarantine = ScientificOutputQuarantineOutcome(
                schema: ScientificOutputTransaction.schema,
                runID: transaction.attemptID,
                status: "STAGED-INCOMPLETE-SCOPED",
                records: inventory.records.mapValues {
                    ScientificQuarantinedArtifactRecord(
                        requestedPath: $0.requestedPath,
                        path: $0.path,
                        sizeBytes: $0.sizeBytes,
                        sha256: $0.sha256,
                        status: $0.status
                    )
                },
                blockers: inventory.blockers
            )
        } else {
            quarantine = try ScientificOutputQuarantine.quarantine(
                artifacts: [
                    ScientificQuarantineArtifact(
                        label: "collision64",
                        requestedPath: outPath
                    ),
                    ScientificQuarantineArtifact(
                        label: "hdr32",
                        requestedPath: linear32OutPath
                    ),
                    ScientificQuarantineArtifact(
                        label: "image",
                        requestedPath: imageOutPath
                    ),
                    ScientificQuarantineArtifact(
                        label: "collisionMetadata",
                        requestedPath: collisionMetadataPath
                    ),
                    ScientificQuarantineArtifact(
                        label: "hdr32Metadata",
                        requestedPath: hdr32MetadataPath
                    ),
                    ScientificQuarantineArtifact(
                        label: "exposureDiagnostics",
                        requestedPath:
                            imageOutPath + ".exposure_debug.json"
                    ),
                ]
            )
        }
        blockers.append(contentsOf: quarantine.blockers)
        guard let collision = quarantine.records["collision64"],
              let hdr = quarantine.records["hdr32"],
              let image = quarantine.records["image"],
              let collisionMetadata =
                quarantine.records["collisionMetadata"],
              let hdr32Metadata = quarantine.records["hdr32Metadata"],
              let exposureDiagnostics =
                quarantine.records["exposureDiagnostics"] else {
            throw NSError(
                domain: "Blackhole.ScientificRenderResult",
                code: 2,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "scientific output quarantine did not return its exact " +
                        "artifact set; completion remains disabled",
                ]
            )
        }
        if collision.sizeBytes != UInt64(max(expectedCollisionBytes, 0)) {
            blockers.append("COLLISION64_SIZE_MISMATCH")
        }
        if hdr.sizeBytes != UInt64(max(expectedHDR32Bytes, 0)) {
            blockers.append("HDR32_SIZE_MISMATCH")
        }
        let (pixelCount, pixelCountOverflow) =
            meta.width.multipliedReportingOverflow(by: meta.height)
        let (canonicalCollisionBytes, collisionSizeOverflow) =
            pixelCount.multipliedReportingOverflow(
                by: MemoryLayout<CollisionInfo>.stride
            )
        let (canonicalHDRBytes, hdrSizeOverflow) =
            pixelCount.multipliedReportingOverflow(
                by: MemoryLayout<SIMD4<Float>>.stride
            )
        if pixelCountOverflow || collisionSizeOverflow ||
            meta.collisionStride != MemoryLayout<CollisionInfo>.stride ||
            expectedCollisionBytes != canonicalCollisionBytes {
            blockers.append("COLLISION64_ABI_OR_GEOMETRY_SIZE_MISMATCH")
        }
        if pixelCountOverflow || hdrSizeOverflow ||
            expectedHDR32Bytes != canonicalHDRBytes {
            blockers.append("HDR32_ABI_OR_GEOMETRY_SIZE_MISMATCH")
        }
        var semanticBlockers = [String]()
        var collisionSemanticScan:
            ScientificCollisionSemanticScanV1?
        var hdr32SemanticScan: ScientificHDR32SemanticScanV1?
        let collisionGeometryValid =
            !pixelCountOverflow && !collisionSizeOverflow &&
            pixelCount > 0 && canonicalCollisionBytes > 0 &&
            meta.collisionStride == MemoryLayout<CollisionInfo>.stride &&
            expectedCollisionBytes == canonicalCollisionBytes &&
            collision.sizeBytes == UInt64(canonicalCollisionBytes)
        let hdr32GeometryValid =
            !pixelCountOverflow && !hdrSizeOverflow &&
            pixelCount > 0 && canonicalHDRBytes > 0 &&
            expectedHDR32Bytes == canonicalHDRBytes &&
            hdr.sizeBytes == UInt64(canonicalHDRBytes)
        if let transaction {
            if collisionGeometryValid {
                do {
                    collisionSemanticScan =
                        try transaction
                            .withSealedPrimaryArtifactReadDescriptor(
                                executionPath: outPath,
                                expectedBytes:
                                    UInt64(canonicalCollisionBytes)
                            ) { descriptor in
                                try ScientificPersistedArtifactScanner
                                    .scanCollision64(
                                        descriptor: descriptor,
                                        pixelCount: pixelCount,
                                        expectedSHA256: collision.sha256,
                                        expectedTerminalCounts:
                                            meta.rayTerminalCounts
                                    )
                            }
                    semanticBlockers.append(
                        contentsOf:
                            collisionSemanticScan?.blockers ?? []
                    )
                } catch {
                    semanticBlockers.append(
                        "COLLISION64_PERSISTED_SEMANTIC_SCAN_UNAVAILABLE"
                    )
                }
            } else {
                semanticBlockers.append(
                    "COLLISION64_PERSISTED_SEMANTIC_SCAN_UNAVAILABLE"
                )
            }
            if hdr32GeometryValid {
                do {
                    hdr32SemanticScan =
                        try transaction
                            .withSealedPrimaryArtifactReadDescriptor(
                                executionPath: linear32OutPath,
                                expectedBytes: UInt64(canonicalHDRBytes)
                            ) { descriptor in
                                try ScientificPersistedArtifactScanner
                                    .scanHDR32(
                                        descriptor: descriptor,
                                        pixelCount: pixelCount,
                                        collisionHitMask:
                                            collisionSemanticScan?.hitMask,
                                        expectedSHA256: hdr.sha256
                                    )
                            }
                    semanticBlockers.append(
                        contentsOf:
                            hdr32SemanticScan?.blockers ?? []
                    )
                } catch {
                    semanticBlockers.append(
                        "HDR32_PERSISTED_SEMANTIC_SCAN_UNAVAILABLE"
                    )
                }
            } else {
                semanticBlockers.append(
                    "HDR32_PERSISTED_SEMANTIC_SCAN_UNAVAILABLE"
                )
            }
        } else {
            semanticBlockers.append(
                "PERSISTED_PRIMARY_DESCRIPTOR_AUTHORITY_UNAVAILABLE"
            )
        }
        blockers.append(contentsOf: semanticBlockers)
        let terminalCount = meta.rayTerminalCounts.values.reduce(0, +)
        if !meta.rayTerminalLedgerComplete ||
            meta.rayTerminalExpectedRays == 0 ||
            meta.rayTerminalConsistencyFailures != 0 ||
            terminalCount != meta.rayTerminalExpectedRays {
            blockers.append("RUNTIME_TERMINAL_LEDGER_INCOMPLETE")
        }

        // CollisionInfo64 currently exposes a complete terminal accounting
        // ledger, but it does not persist a per-render Schwarzschild null
        // residual/conserved-quantity summary. Never upgrade an admitted run to
        // completed until that telemetry is added and bounded.
        blockers.append("RUNTIME_NULL_INVARIANT_SUMMARY_UNAVAILABLE")
        blockers.append("RUNTIME_DEVICE_IDENTITY_ATTESTATION_UNAVAILABLE")
        blockers.append("CONTENT_ADDRESSED_RESULT_SEAL_UNAVAILABLE")
        blockers.append("RESULT_SIGNATURE_AND_INDEPENDENT_VERIFICATION_UNAVAILABLE")
        blockers.append("PREVIEW_ENCODER_PRODUCT_BINDING_UNAVAILABLE")

        let resultSidecarPath: String
        if let transaction {
            resultSidecarPath = transaction.incompleteResultPath
        } else {
            resultSidecarPath =
                try ScientificOutputQuarantine.resultSidecarPath(
                    requestedImagePath: imageOutPath,
                    runID: quarantine.runID
                )
        }
        let requestedOutputs = ScientificRequestedOutputPaths(
            collision64: config.outPath,
            hdr32: config.linear32OutPath,
            image: config.imageOutPath
        )
        let executionOutputs = ScientificExecutionOutputPaths(
            collision64: outPath,
            hdr32: linear32OutPath,
            image: imageOutPath
        )
        let semanticValidation =
            ScientificPersistedArtifactSemanticValidationV1(
                schema:
                    "blackhole-scientific-persisted-artifact-" +
                    "semantic-validation-v1",
                status:
                    collisionSemanticScan != nil &&
                    hdr32SemanticScan != nil &&
                    semanticBlockers.isEmpty
                        ? "PASS-SCOPED"
                        : "FAIL-CLOSED",
                descriptorAuthority:
                    "transaction-retained-descriptor-sealed-after-pread-v1",
                collisionRecordCount:
                    collisionSemanticScan?.recordCount ?? 0,
                collisionHitCount:
                    collisionSemanticScan?.hitCount ?? 0,
                collisionTerminalCounts:
                    collisionSemanticScan?.terminalCounts ?? [:],
                collisionSHA256:
                    collisionSemanticScan?.sha256 ?? "",
                hdr32PixelCount:
                    hdr32SemanticScan?.pixelCount ?? 0,
                hdr32FinitePixelCount:
                    hdr32SemanticScan?.finitePixelCount ?? 0,
                hdr32SHA256: hdr32SemanticScan?.sha256 ?? "",
                hdr32ChannelSemantics:
                    "RGB=finite_nonnegative_linear_radiance;" +
                    "W=2_hit_or_-2_background;" +
                    "background_off_RGB=0"
            )
        let result = ScientificRenderResultV2(
            schema: "blackhole-scientific-render-result-v2",
            status: "INCOMPLETE-SCOPED-CLOSED",
            outputTransactionSchema:
                transaction.map {
                    _ in ScientificOutputTransaction.schema
                } ?? "",
            runBindingID: transaction?.runBindingID ?? "",
            attemptID: transaction?.attemptID ?? quarantine.runID,
            requestedOutputs: requestedOutputs,
            executionOutputs: executionOutputs,
            quarantineSchema: quarantine.schema,
            quarantineStatus: quarantine.status,
            quarantineRunID: quarantine.runID,
            resultSidecarPath: resultSidecarPath,
            claimProfile: meta.scienceClaimProfile,
            scopedAllowedClaim: meta.scienceScopedAllowedClaim,
            sourceRadialWindow: meta.scienceSourceRadialWindow,
            emissionAngularLaw: meta.scienceEmissionAngularLaw,
            preRenderAdmissionStatus:
                meta.sciencePreRenderAdmissionStatus,
            admissionLedgerSHA256: meta.scienceLedgerSHA256,
            admissionSignatureSHA256: meta.scienceSignatureSHA256,
            productPairManifestSHA256:
                meta.scienceProductPairManifestSHA256,
            executableSHA256: meta.scienceExecutableSHA256,
            metalLibrarySHA256: meta.scienceMetalLibrarySHA256,
            rendererSourceFileCount:
                meta.scienceRendererSourceFileCount,
            rendererSourceAggregateSHA256:
                meta.scienceRendererSourceAggregateSHA256,
            resolvedConfigSchema: meta.scienceResolvedConfigSchema,
            resolvedConfigSHA256: meta.scienceResolvedConfigSHA256,
            packedParamsSchema: meta.sciencePackedParamsSchema,
            packedParamsFieldCount:
                meta.sciencePackedParamsFieldCount,
            packedParamsCanonicalSHA256:
                meta.sciencePackedParamsCanonicalSHA256,
            collision64: collision,
            hdr32: hdr,
            image: image,
            collisionMetadata: collisionMetadata,
            hdr32Metadata: hdr32Metadata,
            physicsMetadata: hdr32Metadata,
            exposureDiagnostics: exposureDiagnostics,
            terminalCounts: meta.rayTerminalCounts,
            terminalExpectedRays: meta.rayTerminalExpectedRays,
            terminalConsistencyFailures:
                meta.rayTerminalConsistencyFailures,
            terminalLedgerComplete: meta.rayTerminalLedgerComplete,
            terminalInvalidStateSemantics:
                "FC0_nonpositive_or_nonfinite_Teff_including_NT_" +
                "correction_failure_is_invalidState_and_prevents_" +
                "terminalLedgerComplete_v1",
            persistedArtifactSemanticValidation: semanticValidation,
            runtimeInvariantSummaryStatus: "UNAVAILABLE-BLOCKED",
            resultSealStatus:
                "UNSIGNED-MUTABLE-INCOMPLETE-ONLY; COMPLETION_DISABLED",
            blockers: Array(Set(blockers)).sorted(),
            aliasesPublished: false,
            resultSigned: false,
            fullRendererPromotion: false,
            wholeRendererPromotionAllowed: false
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let resultData = try encoder.encode(result)
        let writtenResultSidecarPath: String
        if let transaction {
            writtenResultSidecarPath =
                try transaction.writeIncompleteResultExclusive(
                    data: resultData
                )
        } else {
            writtenResultSidecarPath =
                try ScientificOutputQuarantine.writeResultSidecarExclusive(
                    data: resultData,
                    requestedImagePath: imageOutPath,
                    runID: quarantine.runID
                )
        }
        guard writtenResultSidecarPath == resultSidecarPath else {
            throw NSError(
                domain: "Blackhole.ScientificRenderResult",
                code: 3,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "scientific result sidecar path changed during " +
                        "exclusive publication; completion remains disabled",
                ]
            )
        }
        guard blockers.isEmpty else {
            throw NSError(
                domain: "Blackhole.ScientificRenderResult",
                code: 1,
                userInfo: [
                    NSLocalizedDescriptionKey:
                        "scientific render result is INCOMPLETE-SCOPED; " +
                        "artifacts were retained in private staging; see " +
                        "\(writtenResultSidecarPath): " +
                        Array(Set(blockers)).sorted().joined(separator: ", "),
                ]
            )
        }
    }

    /// Set by --disk-time-sweep for its frame loop: images are encoded and
    /// written on a background queue while the next frame composes.
    nonisolated(unsafe) static var asyncImageWriter: AsyncImageWriter?
    /// Set by --disk-time-sweep --video-out: frames go to this encoder.
    nonisolated(unsafe) static var videoEncoder: VideoEncoderPipe?

    /// Writes a 16-bit RGB frame: to the sweep's video encoder when one is
    /// open, else as a 16-bit PNG (on the async writer during a sweep).
    static func writeImage16(path: String, width: Int, height: Int, rgb16: [UInt16], hdrPQ: Bool = false) throws {
        if let video = videoEncoder {
            try video.submit(width: width, height: height, rgb16: rgb16)
            return
        }
        guard path.lowercased().hasSuffix(".png") else {
            throw NSError(domain: "Blackhole", code: 3, userInfo: [
                NSLocalizedDescriptionKey: "--image-bit-depth 16 needs a .png output (\(path))"])
        }
        if let writer = asyncImageWriter {
            try writer.submitWork { try writePNG16(path: path, width: width, height: height, rgb16: rgb16, hdrPQ: hdrPQ) }
        } else {
            try writePNG16(path: path, width: width, height: height, rgb16: rgb16, hdrPQ: hdrPQ)
        }
    }

    static func writeImage(path: String, width: Int, height: Int, rgb: [UInt8]) throws {
        if let writer = asyncImageWriter {
            try writer.submit(path: path, width: width, height: height, rgb: rgb)
            return
        }
        try writeImageNow(path: path, width: width, height: height, rgb: rgb)
    }

    static func writeImageNow(path: String, width: Int, height: Int, rgb: [UInt8]) throws {
        let ext = URL(fileURLWithPath: path).pathExtension.lowercased()
        if ext == "ppm" {
            try writePPM(path: path, width: width, height: height, rgb: rgb)
            return
        }
        // Every other extension gets a PNG, as the old converters wrote.
        try writePNG(path: path, width: width, height: height, rgb: rgb)
    }

    static func makeMeta(
        config: ResolvedRenderConfig,
        runtime: RenderRuntime,
        composeExposure: Float,
        effectiveTile: Int,
        outWidth: Int,
        outHeight: Int,
        collisionStride: Int,
        metalTraceExecutionKernelName: String,
        worldlineTerminalCounts: [UInt32],
        terminalExpectedRays: UInt64,
        terminalConsistencyFailures: UInt32,
        terminalLedgerComplete: Bool,
        terminalLedgerDiagnosticExemption: String,
        terminalAccountingScope: String
    ) -> RenderMeta {
        let diskModelLabel: String
        if config.ksPrimaryCandidateEnabled {
            diskModelLabel = "none-source-free-terminal-diagnostic-v1"
        } else if config.diskPhysicsModeID == 3 {
            diskModelLabel = "grmhd_scalar_rt_v1"
        } else if config.diskVolumeEnabled {
            diskModelLabel = "volume_rt_v1"
        } else if config.diskAtlasEnabled {
            diskModelLabel = "stage3_atlas_v1"
        } else if config.diskModelResolved == "perlin" {
            diskModelLabel = "perlin_texture_v1"
        } else if config.diskModelResolved == "perlin-ec7" {
            diskModelLabel = "perlin_texture_ec7_v1"
        } else if config.diskModelResolved == "legacy-feb24" {
            diskModelLabel = "legacy_feb24_raw_perlin_v1"
        } else if config.diskModelResolved == "legacy-f552" {
            diskModelLabel = "legacy_f552_cloud_v1"
        } else if config.diskModelResolved == "legacy-periodic-thin" {
            diskModelLabel = "legacy_periodic_thin_93615c3_v1"
        } else {
            diskModelLabel = "streamline_particles_v1"
        }
        let strictNativePrimitiveSource = config.diskVolumeFormatArg == 2
            && config.grmhdCovariantTransferEnabled
        let ksCandidateMinimumStepM = config.ksPrimaryCandidateEnabled
            ? max(min(config.hArg * 0.0001, 1.0e-5), 1.0e-7)
            : 0.0
        let ksCandidateMaximumStepM = config.ksPrimaryCandidateEnabled
            ? max(config.hArg * 8.0, ksCandidateMinimumStepM)
            : 0.0
        let ksCandidateTargetAcceptedStepLimit =
            config.ksPrimaryCandidateEnabled
            ? min(config.maxStepsArg * max(config.kerrSubstepsArg, 1), 40_000)
            : 0
        let ksCandidateAttemptBudget = config.ksPrimaryCandidateEnabled
            ? max(ksCandidateTargetAcceptedStepLimit * 12, 1)
            : 0
        let worldlineTerminalNames = [
            "unset", "diskHit", "horizonCapture", "outerEscape",
            "invalidState", "stepLimit", "adaptiveRejectLimit",
        ]
        let rayTerminalLedger = Dictionary(uniqueKeysWithValues:
            worldlineTerminalCounts.prefix(worldlineTerminalNames.count).enumerated().map { index, count in
                (worldlineTerminalNames[index], UInt64(count))
            }
        )
        let worldlineTerminalLedger = config.observerWorldlineEnabled
            ? rayTerminalLedger
            : [:]
        let expectedWorldlineRays = UInt64(config.width) * UInt64(config.height)
            * UInt64(max(config.observerShutterSamplesPerRow, 1))
        let acceptedWorldlineRays = UInt64(worldlineTerminalLedger["diskHit"] ?? 0)
            + UInt64(worldlineTerminalLedger["horizonCapture"] ?? 0)
            + UInt64(worldlineTerminalLedger["outerEscape"] ?? 0)
        let worldlineLedgerComplete = config.observerWorldlineEnabled &&
            terminalLedgerComplete && terminalExpectedRays == expectedWorldlineRays &&
            acceptedWorldlineRays == expectedWorldlineRays
        let slowLightReadbackSHA256: String = {
            guard !config.observerSlowLightReadbackPath.isEmpty,
                  let data = FileManager.default.contents(
                    atPath: config.observerSlowLightReadbackPath
                  ) else {
                return ""
            }
            return SHA256.hash(data: data).map {
                String(format: "%02x", $0)
            }.joined()
        }()
        return RenderMeta(
            version: "dense_pruned_v16_scientific_admission",
            metalMathMode: compiledMetalMathMode,
            metalLibraryPath: runtime.metalLibraryPath,
            metalLibrarySHA256: runtime.metalLibrarySHA256,
            metalLibraryLoadPolicy: runtime.metalLibraryLoadPolicy,
            productPairPolicy: runtime.productPairPolicy,
            productPairManifestSHA256: runtime.productPairManifestSHA256,
            rendererSourceFileCount: runtime.rendererSourceFileCount,
            rendererSourceAggregateSHA256:
                runtime.rendererSourceAggregateSHA256,
            scienceCertificationRequested:
                config.scientificAdmission.requested,
            scienceCertification:
                config.scientificAdmission.certification,
            sciencePreRenderAdmissionStatus:
                config.scientificAdmission.status,
            scienceCompletionClaim:
                config.scientificAdmission.requested
                    ? "PRE_RENDER_ONLY_NOT_A_COMPLETION_ATTESTATION"
                    : "NOT_REQUESTED",
            scienceClaimProfile:
                config.scientificAdmission.claimProfile,
            scienceScopedAllowedClaim:
                config.scientificAdmission.scopedAllowedClaim,
            scienceSourceRadialWindow:
                config.scientificAdmission.sourceRadialWindow,
            scienceEmissionAngularLaw:
                config.scientificAdmission.emissionAngularLaw,
            scienceLedgerPath:
                config.scientificAdmission.ledgerPath,
            scienceLedgerSHA256:
                config.scientificAdmission.ledgerSHA256,
            scienceSignaturePath:
                config.scientificAdmission.signaturePath,
            scienceSignatureSHA256:
                config.scientificAdmission.signatureSHA256,
            scienceSignatureSchema:
                config.scientificAdmission.signatureSchema,
            scienceSignatureAlgorithm:
                config.scientificAdmission.signatureAlgorithm,
            scienceSignatureKeyID:
                config.scientificAdmission.signatureKeyID,
            scienceProductPairManifestSHA256:
                config.scientificAdmission.productPairManifestSHA256,
            scienceExecutableSHA256:
                config.scientificAdmission.executableSHA256,
            scienceMetalLibrarySHA256:
                config.scientificAdmission.metalLibrarySHA256,
            scienceRendererSourceFileCount:
                config.scientificAdmission.rendererSourceFileCount,
            scienceRendererSourceAggregateSHA256:
                config.scientificAdmission.rendererSourceAggregateSHA256,
            scienceResolvedConfigSchema:
                config.scientificAdmission.resolvedConfigSchema,
            scienceResolvedConfigSHA256:
                config.scientificAdmission.resolvedConfigSHA256,
            sciencePackedParamsSchema:
                config.scientificAdmission.packedParamsSchema,
            sciencePackedParamsFieldCount:
                config.scientificAdmission.packedParamsFieldCount,
            sciencePackedParamsCanonicalSHA256:
                config.scientificAdmission.packedParamsCanonicalSHA256,
            scienceEvidenceCount:
                config.scientificAdmission.evidenceCount,
            scienceFullRendererPromotion:
                config.scientificAdmission.fullRendererPromotion,
            scienceWholeRendererPromotionAllowed:
                config.scientificAdmission.wholeRendererPromotionAllowed,
            metalFunctionConstantMetric: runtime.metalFunctionConstantMetric,
            metalFunctionConstantVisibleMode: runtime.metalFunctionConstantVisibleMode,
            metalFunctionConstantTraceDebugOff: runtime.metalFunctionConstantTraceDebugOff,
            metalFunctionConstantGRMHDWeightMode: runtime.metalFunctionConstantGRMHDWeightMode,
            metalFunctionConstantVisibleEmissionMode: runtime.metalFunctionConstantVisibleEmissionMode,
            metalFunctionConstantCovariantGRMHDRT: runtime.metalFunctionConstantCovariantGRMHDRT,
            metalFunctionConstantKerrChart: runtime.metalFunctionConstantKerrChart,
            mriEddyModeTable: runtime.mriEddyModeTable != nil,
            metalCollisionTraceKernelName: runtime.collisionTraceKernelName,
            metalLinearTraceKernelName: runtime.linearTraceKernelName,
            metalTraceExecutionKernelName: metalTraceExecutionKernelName,
            geodesicIntegrator: config.geodesicIntegratorName,
            ksPrimaryCandidateEnabled: config.ksPrimaryCandidateEnabled,
            ksPrimaryCandidateCoordinateChart: config.ksPrimaryCandidateEnabled
                ? "physical-outgoing-cartesian-KS-via-Tprime=-U,aprime=-a"
                : "not-active",
            ksPrimaryCandidateDiagnosticSchema: config.ksPrimaryCandidateEnabled
                ? "KSPrimaryCandidateTerminalV2"
                : "not-active",
            ksPrimaryCandidateEffectiveRelativeTolerance:
                max(config.kerrTolArg, 1.0e-6),
            ksPrimaryCandidateHamiltonianCap: min(
                2.0e-3,
                max(2.0e-4, 16.0 * max(config.kerrTolArg, 1.0e-6))
            ),
            ksPrimaryCandidateKillingCap: min(
                2.0e-3,
                max(2.0e-4, 16.0 * max(config.kerrTolArg, 1.0e-6))
            ),
            ksPrimaryCandidateKillingTensorCap: min(
                2.0e-3,
                max(2.0e-4, 16.0 * max(config.kerrTolArg, 1.0e-6))
            ),
            ksPrimaryCandidateExactInitialCanonicalStateReadback:
                config.ksPrimaryCandidateEnabled,
            ksPrimaryCandidateEventRadiusToleranceM:
                config.ksPrimaryCandidateEnabled ? 2.0e-5 : 0.0,
            ksPrimaryCandidateEventScanIntervals:
                0,
            ksPrimaryCandidateEventBisectionIterations:
                0,
            ksPrimaryCandidateEventCertificateScope:
                config.ksPrimaryCandidateEnabled
                ? "represented-binary32-cubic-Hermite-position-interpolant-only;not-continuum-geodesic"
                : "not-active",
            ksPrimaryCandidateEventCertificateEnabledMask:
                config.ksPrimaryCandidateEnabled ? 3 : 0,
            ksPrimaryCandidateEventCertificateFastNoEventProof:
                config.ksPrimaryCandidateEnabled
                ? "outward-binary32-interval-Hermite-control-AABB-Kerr-radius-and-surface-hull-v1"
                : "not-active",
            ksPrimaryCandidateEventCertificateFallback:
                config.ksPrimaryCandidateEnabled
                ? "global-strict-surface-derivative-interval-single-dyadic-child-depth20-v1"
                : "not-active",
            ksPrimaryCandidateEventCertificateConstantStorage:
                config.ksPrimaryCandidateEnabled,
            ksPrimaryCandidateEventCertificateTargetDepth:
                config.ksPrimaryCandidateEnabled ? 20 : 0,
            ksPrimaryCandidateEventCertificateMaximumDepth:
                config.ksPrimaryCandidateEnabled ? 20 : 0,
            ksPrimaryCandidateEventCertificateNodeBudget:
                0,
            ksPrimaryCandidateEventCertificateStackBudget:
                0,
            ksPrimaryCandidateEventDirectRefinementIterations:
                config.ksPrimaryCandidateEnabled ? 32 : 0,
            ksPrimaryCandidateMinimumStepM: ksCandidateMinimumStepM,
            ksPrimaryCandidateMaximumStepM: ksCandidateMaximumStepM,
            ksPrimaryCandidateTargetAcceptedStepLimit:
                ksCandidateTargetAcceptedStepLimit,
            ksPrimaryCandidateAttemptBudget: ksCandidateAttemptBudget,
            ksPrimaryCandidateKillingDriftNormalization:
                config.ksPrimaryCandidateEnabled
                ? "abs(delta-pT-or-delta-(x*pY-y*pX))/max(length(P0),abs(pPhi0),FLT_MIN)"
                : "not-active",
            ksPrimaryCandidateKillingTensorDriftNormalization:
                config.ksPrimaryCandidateEnabled
                ? "abs(K-K0)/(pTheta0^2+(abs(pPhi0)/sinTheta0+abs(a*pT0)*sinTheta0)^2+M^2*dot(P0,P0));K=pTheta^2+(pPhi/sinTheta+a*pT*sinTheta)^2"
                : "not-active",
            ksPrimaryCandidateFailureDiagnosticEncoding:
                config.ksPrimaryCandidateEnabled
                ? "failure:noise=stage(1...16);successful-terminal:noise=max-normalized-pT-or-pPhi-drift"
                : "not-active",
            ksPrimaryCandidateEventPolicy: config.ksPrimaryCandidateEnabled
                ? "outward-binary32-interval-Hermite-control-hull-Kerr-radius-and-surface-derivative-monotone-dyadic-depth20-constant-storage-horizon-escape-v1;fresh-K-aware-direct-fractional-DP5-refine32;retry-half-step-on-ambiguous;not-continuum-certified"
                : "not-active",
            ksPrimaryCandidateScientificPromotionAllowed: false,
            spectralEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.spectralEncoding,
            gFactorEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.diskPhysicsModeID == 0
                ? "unclamped_invariant_eobs_over_eemit_v1"
                : config.grmhdCovariantTransferEnabled
                    ? "covariant_qobs_over_qfluid_v1"
                    : "model_dependent_legacy_v0",
            collisionTemperatureEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.grmhdCovariantTransferEnabled
                ? "observed-single-frequency-planck-brightness-temperature-cgs-v1"
                : config.diskPhysicsModeID == 0
                    ? "authoritative_Teff_K_before_fcol_v1"
                    : "model_dependent_temperature_v0",
            collisionTemperatureModel: {
                if config.ksPrimaryCandidateEnabled {
                    return "not-applicable-source-free-terminal-diagnostic"
                }
                if config.grmhdCovariantTransferEnabled {
                    return "planck-law-inversion-of-observed-specific-intensity-v1"
                }
                guard config.diskPhysicsModeID == 0 else { return "not-applicable" }
                if config.visibleTeffModelID == 3 { return "normalized_page_thorne_shape_t0_v1" }
                if config.visibleTeffModelID == 4 { return "parametric_slim_inspired_v1" }
                return "page_thorne_teff_mdot_edd_outer_taper_v1"
            }(),
            emissionAngleEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.diskPhysicsModeID == 0
                ? "direct_world.w=-(1+mu_emit),v1"
                : "coordinate_direction_legacy_v0",
            emissionAngleRoundoffEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.diskPhysicsModeID == 0
                ? "v_disk.w=max(mu_raw-1,0);projection<=16-float-ulp-at-unity-v1"
                : "not-applicable",
            thinSurfaceGeometry: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : config.diskPhysicsModeID == 0
                ? "equatorial_zero_thickness_v1"
                : "not-applicable",
            diskModel: diskModelLabel,
            bridgeCoordinateFrame: config.ksPrimaryCandidateEnabled
                ? "not-applicable-source-free-terminal-diagnostic"
                : "camera_world_xy_disk, r_norm=r/rs, z_norm=z/rs, phi=atan2(y,x)",
            bridgeFields: config.ksPrimaryCandidateEnabled
                ? []
                : ["emit_r_norm", "emit_phi", "emit_z_norm", "ct", "T", "v_disk", "direct_world", "noise"],
            width: config.width,
            height: config.height,
            preset: config.preset,
            rcp: config.rcp,
            h: config.hArg,
            maxSteps: config.maxStepsArg,
            camX: config.camXFactor,
            camY: config.camYFactor,
            camZ: config.camZFactor,
            fov: config.fovDeg,
            roll: config.rollDeg,
            observerFrameRequested: config.observerFrameRequested,
            observerFrameResolved: config.observerFrameResolved,
            observerBoostBase: config.observerBoostBase,
            observerBetaR: config.observerBetaR,
            observerBetaTheta: config.observerBetaTheta,
            observerBetaPhi: config.observerBetaPhi,
            observerOrbitStability: config.observerOrbitStability,
            observerEventBL: [config.observerStateV1.eventBL.x, config.observerStateV1.eventBL.y, config.observerStateV1.eventBL.z, config.observerStateV1.eventBL.w].map(Double.init),
            observerFourVelocityBL: [config.observerStateV1.uBL.x, config.observerStateV1.uBL.y, config.observerStateV1.uBL.z, config.observerStateV1.uBL.w].map(Double.init),
            observerTetradRightBL: [config.observerStateV1.eRightBL.x, config.observerStateV1.eRightBL.y, config.observerStateV1.eRightBL.z, config.observerStateV1.eRightBL.w].map(Double.init),
            observerTetradUpBL: [config.observerStateV1.eUpBL.x, config.observerStateV1.eUpBL.y, config.observerStateV1.eUpBL.z, config.observerStateV1.eUpBL.w].map(Double.init),
            observerTetradBackBL: [config.observerStateV1.eBackBL.x, config.observerStateV1.eBackBL.y, config.observerStateV1.eBackBL.z, config.observerStateV1.eBackBL.w].map(Double.init),
            observerUNormResidual: Double(config.observerStateV1.diagnostics.y),
            observerHandedness: Double(config.observerStateV1.diagnostics.w),
            observerMassSolar: Double(config.observerStateV1.scales.x),
            observerSpinScale: Double(config.observerStateV1.scales.y),
            observerRgMeters: Double(config.observerStateV1.scales.z),
            observerTgSeconds: Double(config.observerStateV1.scales.w),
            observerABI: "ObserverStateV1/128-byte/buffer4/BL(t,r,theta,phi)/scales=(M_sun,chi,rg_m,tg_s)/q=-k",
            rayCanonicalNormalization: config.ksPrimaryCandidateEnabled
                ? "outgoing-KS-past-directed-q=-u+sum_i(n^i*e_i)-with-p.u_obs=1-v1"
                : config.metricArg == 1 && config.observerStateV1.scales.y != 0.0
                ? "observer-frequency-q/(q.u_obs)-v2"
                : "schwarzschild-static-compatible-v1",
            observerRayDiagnosticEncoding: config.ksPrimaryCandidateEnabled
                ? "not-applicable-use-KSPrimaryCandidateTerminalV2"
                : config.metricArg == 1 && config.observerStateV1.scales.y != 0.0
                ? "CollisionInfo-v_disk=(q_phi,q_r,q_theta,schema=2),direct_world.w=q_t"
                : "CollisionInfo-v_disk=(legacy-angular,q_r,q_theta,schema=1)",
            kerrTerminalInvariantEncoding: {
                if config.ksPrimaryCandidateEnabled {
                    return "KSPrimaryCandidateTerminalV2:hit=0;terminalStatus=physical-terminal;ct=final-r/M;T=max-normalized-|2H|;v_disk=exact-initial-X(Tprime,x,y,z);direct_world=exact-initial-P(pTprime,px,py,pz);noise=max-normalized-pT-or-pPhi-drift-or-failure-stage;emit_r=max-normalized-Killing-tensor-K-drift;emit_phi=max-embedded-error;emit_z=affine-span/M;all-invariant-maxima-include-fresh-certified-bracket-direct-DP5-probes"
                }
                return config.metricArg == 1 &&
                    config.observerStateV1.scales.y != 0.0
                    ? "non-hit-CollisionInfo64-only:direct_world.w=q_t,noise=Q;all-over-(q.u_obs);schema=v2-in-RenderMeta;emit_phi=accepted-steps"
                    : "not-applicable"
            }(),
            observerWorldlineEnabled: config.observerWorldlineEnabled,
            observerWorldlineMode: config.observerWorldlineMode,
            observerWorldlineAttitude: config.observerWorldlineAttitude,
            observerShutterMode: config.observerShutterMode,
            observerSourceTiming: config.observerSourceTiming,
            observerTauOpenSeconds: config.observerTauOpenSeconds,
            observerTauCloseSeconds: config.observerTauCloseSeconds,
            observerAcquisitionEndSeconds: config.observerAcquisitionEndSeconds,
            observerRollingRowDelaySeconds: config.observerRollingRowDelaySeconds,
            observerShutterSamplesPerRow: config.observerShutterSamplesPerRow,
            observerWorldlineEventCount: config.observerWorldlineSamplesV1.count,
            observerWorldlineTransportSteps: config.observerWorldlineTransportSteps,
            observerWorldlineTransportValidationSteps: config.observerWorldlineTransportValidationSteps,
            observerWorldlineTransportRefinementMax: config.observerWorldlineTransportRefinementMax,
            observerWorldlineTransportScheme: "binary64 RK4, h/2 production + h step-halving audit, no re-orthonormalization",
            observerWorldlineScheduleBytes: config.observerWorldlineScheduleBytes,
            observerWorldlineMaxBatchBytes: config.observerWorldlineMaxBatchBytes,
            observerWorldlineMaxUNormResidual: Double(config.observerWorldlineHeaderV1.diagnostics.x),
            observerWorldlineMaxGramResidual: Double(config.observerWorldlineHeaderV1.diagnostics.y),
            observerWorldlineMaxOrientationDrift: Double(config.observerWorldlineHeaderV1.diagnostics.z),
            observerWorldlineMaxPackedGramResidual: Double(config.observerWorldlineHeaderV1.diagnostics.w),
            observerWorldlineABI: "ObserverWorldlineHeaderV1/64-byte/buffer6 + ObserverWorldlineSampleV1/160-byte/buffer7",
            observerPrimaryRayRetracePerShutterEvent: config.observerWorldlineEnabled,
            observerSourceFrozenAcrossShutter: config.observerWorldlineEnabled &&
                !config.observerSlowLightPeriodicFixtureEnabled,
            observerApparentRotation: config.observerApparentRotationV1,
            rayTerminalCounts: rayTerminalLedger,
            rayTerminalExpectedRays: terminalExpectedRays,
            rayTerminalConsistencyFailures: UInt64(terminalConsistencyFailures),
            rayTerminalLedgerComplete: terminalLedgerComplete,
            rayTerminalDiagnosticExemption: terminalLedgerDiagnosticExemption,
            rayTerminalAccountingScope: terminalAccountingScope,
            rayTerminalInvalidStateSemantics:
                config.ksPrimaryCandidateEnabled
                ? "KSPrimaryCandidateTerminalV2_launch-metric-DP5-H-Killing-vector-Killing-tensor-event-stages-fail-closed-and-prevent-terminal-ledger-completion"
                : "FC0_nonpositive_or_nonfinite_Teff_including_NT_" +
                    "correction_failure_is_invalidState_and_prevents_" +
                    "terminalLedgerComplete_v1",
            observerWorldlineTerminalCounts: worldlineTerminalLedger,
            observerWorldlineTerminalLedgerComplete: worldlineLedgerComplete,
            observerWorldlineWarmServeAllowed: false,
            observerWorldlineRawRadiancePath: config.observerWorldlineRadianceOutPath,
            observerWorldlineRawRadianceEncoding: config.observerWorldlineRadianceOutPath.isEmpty
                ? "none"
                : "row-major float32x4 linear observer-frame radiance; rgb physical average, w hit/background sentinel",
            observerSlowLightClaimAllowed: config.observerWorldlineEnabled &&
                config.observerSourceTiming == "slow-light",
            observerSlowLightEmissionTimeEncoding:
                config.observerWorldlineEnabled &&
                config.observerSourceTiming == "slow-light"
                    ? "t_emit/M=ObserverStateV1.eventBL.x+CollisionInfo.ct/(0.5*Params.rs); signed backward-q=-k coordinate-time offset; abs forbidden"
                    : "not-active",
            observerSlowLightPeriodicFixtureEnabled:
                config.observerSlowLightPeriodicFixtureEnabled,
            observerSlowLightPeriodicFixturePeriodM:
                config.observerSlowLightPeriodicFixtureEnabled ? 32.0 : 0.0,
            observerSlowLightPeriodicFixtureEpsilon:
                config.observerSlowLightPeriodicFixtureEnabled ? 0.08 : 0.0,
            observerDynamicSourceSlowLightExercised:
                config.observerSourceTiming == "slow-light" &&
                config.observerSlowLightPeriodicFixtureEnabled,
            observerSlowLightReadbackPath:
                config.observerSlowLightReadbackPath,
            observerSlowLightReadbackSchema:
                config.observerSlowLightReadbackPath.isEmpty
                    ? "none"
                    : "observerSlowLightRayReadbackV1",
            observerSlowLightReadbackStrideBytes:
                config.observerSlowLightReadbackPath.isEmpty ? 0 : 48,
            observerSlowLightReadbackSHA256: slowLightReadbackSHA256,
            observerSlowLightCoordinateTimeUnit:
                config.observerSourceTiming == "slow-light" ? "M" : "not-active",
            observerSlowLightScientificPromotionAllowed: false,
            diskH: config.diskHFactor,
            metric: config.metricName,
            spin: config.spinArg,
            kerrTol: config.kerrTolArg,
            kerrHorizonPaddingEpsilon:
                config.ksPrimaryCandidateEnabled ? 0.0 : 1.0e-5,
            kerrCaptureExcisionProductionDefaultFactor:
                config.ksPrimaryCandidateEnabled ? 0.0 : 32.0,
            kerrCaptureExcisionProductionPolicy:
                config.ksPrimaryCandidateEnabled
                ? "exact-r_plus-outgoing-KS-radial-event-with-declared-root-residual;no-BL-excision"
                : "r_excision=r_plus*(1+32*epsilon_h); binary32 BL conditioning boundary with conserved-radial-potential no-turn certificate; validation-only Metal macro overrides are recorded by benchmark manifest",
            kerrEscapeMult: config.kerrEscapeMultArg,
            kerrChart: config.metricName != "kerr"
                ? "not-applicable"
                : (config.kerrChartMode == 1
                    ? (config.spinArg == 0.0
                        ? "schwarzschild-planar (a=0)"
                        : "outgoing-cartesian-kerr-schild-thin-surface-v1")
                    : "boyer-lindquist"),
            kerrSubsteps: config.kerrSubstepsArg,
            kerrRadialScale: config.kerrRadialScaleArg,
            kerrAzimuthScale: config.kerrAzimuthScaleArg,
            kerrImpactScale: config.kerrImpactScaleArg,
            diskFlowTime: config.diskFlowTimeArg,
            diskOrbitalBoost: config.diskOrbitalBoostArg,
            diskRadialDrift: config.diskRadialDriftArg,
            diskTurbulence: config.diskTurbulenceArg,
            diskOrbitalBoostInner: config.diskOrbitalBoostInnerArg,
            diskOrbitalBoostOuter: config.diskOrbitalBoostOuterArg,
            diskRadialDriftInner: config.diskRadialDriftInnerArg,
            diskRadialDriftOuter: config.diskRadialDriftOuterArg,
            diskTurbulenceInner: config.diskTurbulenceInnerArg,
            diskTurbulenceOuter: config.diskTurbulenceOuterArg,
            diskFlowStep: config.diskFlowStepArg,
            diskFlowSteps: config.diskFlowStepsArg,
            diskMdotEdd: config.diskMdotEddArg,
            diskRadiativeEfficiency: config.diskRadiativeEfficiencyArg,
            diskPhysicsModeID: config.diskPhysicsModeID,
            metalFunctionConstantPhysicsMode: runtime.metalFunctionConstantPhysicsMode,
            diskPhysicsImplementationID: {
                switch config.diskPhysicsModeID {
                case 0: return "legacy-thin-surface-v1"
                case 1: return "puffed-thin-phenomenological-v1"
                case 2:
                    return config.diskVolumeEnabled
                        ? "analytic-lte-gray-volume-surrogate-v1"
                        : "precision-thin-profile-v1"
                case 3:
                    return config.grmhdCovariantTransferEnabled
                        ? "grmhd-covariant-scalar-volume-rt-v1"
                        : "grmhd-volume-rt-diagnostic-v1"
                default: return "invalid"
                }
            }(),
            diskPhysicsMode: config.diskPhysicsModeArg,
            diskPlungeFloor: config.diskPlungeFloorArg,
            diskThickScale: config.diskThickScaleArg,
            diskColorFactor: config.diskColorFactorArg,
            diskReturningRad: config.diskReturningRadArg,
            diskPrecisionTexture: config.diskPrecisionTextureArg,
            diskPrecisionClouds: config.diskPrecisionCloudsEnabled,
            diskCloudCoverage: config.diskCloudCoverageArg,
            diskCloudOpticalDepth: config.diskCloudOpticalDepthArg,
            diskCloudPorosity: config.diskCloudPorosityArg,
            diskCloudShadowStrength: config.diskCloudShadowStrengthArg,
            diskReturnBounces: config.diskReturnBouncesArg,
            diskRTSteps: config.diskRTStepsArg,
            diskScatteringAlbedo: config.diskScatteringAlbedoArg,
            diskVolumeEnabled: config.diskVolumeEnabled,
            diskVolumeFormat: config.diskVolumeFormatArg == 2
                ? "grmhd_native_harm_dual_float4_v1"
                : (config.diskVolumeFormatArg == 1 ? "grmhd_dual_float4" : "legacy_float4"),
            diskVolumePath: config.diskVolumeLegacyEnabled ? config.diskVolumePathArg : "",
            diskVol0Path: config.diskVol0PathResolved,
            diskVol1Path: config.diskVol1PathResolved,
            diskVolumeR: config.diskVolumeR,
            diskVolumePhi: config.diskVolumePhi,
            diskVolumeZ: config.diskVolumeZ,
            diskVolumeRNormMin: config.diskVolumeRMin,
            diskVolumeRNormMax: config.diskVolumeRMax,
            diskVolumeZNormMax: config.diskVolumeZMax,
            diskVolumeTauScale: config.diskVolumeTauScaleArg,
            grmhdPhysicalUnitsCalibrated: config.grmhdPhysicalUnitsCalibrated,
            grmhdExactPrimitiveVectors: config.grmhdExactPrimitiveVectors,
            grmhdFinitePositiveThetaeField:
                config.grmhdFinitePositiveThetaeField,
            grmhdThetaeMinimum: config.grmhdThetaeMinimum,
            grmhdThetaeMaximum: config.grmhdThetaeMaximum,
            grmhdPhysicalUnitsSidecarRole: "verified-input-scale-bridge-only",
            grmhdPhysicalUnitsSidecarRenderClassification:
                config.grmhdPhysicalUnitsSidecarRenderClassification,
            grmhdPhysicalUnitsSidecarCalibrationScope:
                config.grmhdPhysicalUnitsSidecarCalibrationScope,
            grmhdPhysicalUnitsStatus: config.grmhdPhysicalUnitsStatus,
            grmhdPhysicalUnitsMetadataSHA256: config.grmhdPhysicalUnitsMetadataSHA256,
            grmhdPhysicalUnitsABI: config.grmhdRuntimeNativePrimitiveSampling
                ? "GRMHDPhysicalUnitsV1/96-byte/buffer5/runtime-native-bit11+GRMHDNativeGridV1/128-byte/buffer8"
                : "GRMHDPhysicalUnitsV1/96-byte/buffer5/exact-primitive-vector-flag-bit7",
            grmhdAbsoluteFluxClaimAllowed: false,
            grmhdCovariantTransferRequested: config.grmhdCovariantTransferRequested,
            grmhdCovariantTransferEnabled: config.grmhdCovariantTransferEnabled,
            grmhdCovariantTransferStatus: config.grmhdCovariantTransferStatus,
            grmhdCovariantRuntimeContract: config.grmhdCovariantTransferEnabled
                ? "runtime-gated-rt-cov-1b-candidate-v1"
                : "not-active",
            grmhdCovariantCoefficientModel: config.grmhdCovariantTransferEnabled
                ? "pinned-ipole-symphony-dexter-thermal-stokes-I"
                : "not-active",
            grmhdCovariantCoefficientApplicability: config.grmhdCovariantTransferEnabled
                ? "hot-electron-domain-benchmark-only-not-full-snapshot-paper-grade"
                : "not-active",
            grmhdCovariantThetaeDomain: config.grmhdCovariantTransferEnabled
                ? "Theta_e>3-strict-after-local-interpolation"
                : "not-active",
            grmhdCovariantFrequencyDomain: config.grmhdCovariantTransferEnabled
                ? "nu_emit/nu_c>1-strict"
                : "not-active",
            grmhdCovariantNuCriticalDefinition: config.grmhdCovariantTransferEnabled
                ? "nu_c=(3/2)*(e*B/(2*pi*m_e*c))*sin(theta_B)*Theta_e^2"
                : "not-active",
            grmhdCovariantPinnedEvaluationFrequency: config.grmhdCovariantTransferEnabled
                ? "nu_s=nu_c+1-Hz"
                : "not-active",
            grmhdCovariantCoefficientExclusionBehavior: config.grmhdCovariantTransferEnabled
                ? "j_nu=alpha_nu=0-coefficient-domain-excluded-not-invalid"
                : "not-active",
            grmhdCovariantAnalyticExactZeroBoundary: config.grmhdCovariantTransferEnabled
                ? "ne=0-or-B=0-or-sinPitch=0-fit-not-evaluated-successful-zero-not-excluded"
                : "not-active",
            grmhdCovariantMagnetizationPolicy: config.grmhdCovariantTransferEnabled
                ? "sigma=b_mu*b^mu/rho<=1-inclusive-local-after-interpolation-precedence"
                : "not-active",
            grmhdCovariantExclusionDebugViews: config.grmhdCovariantTransferEnabled
                ? "ID66=coefficient-domain-excluded;ID67=magnetization-excluded;payload(noise=excludedPathRs/totalValidSamplePathRs,emit_r_norm=excludedSampleCount,emit_phi=excludedPathRs,emit_z_norm=totalValidSamplePathRs)"
                : "not-active",
            grmhdCovariantInvariantDenseDebugViews:
                config.grmhdCovariantTransferEnabled
                    ? "ID68=invariant-dense-count;ID69=invariant-dense-correction;payload(noise=selectedScalar,emit_r_norm=invariantSeparatedDenseNodeCount,emit_phi=maxRelativeMomentumCorrection,emit_z_norm=totalValidSamplePathRs)"
                    : "not-active",
            grmhdCovariantCoefficientUnits: config.grmhdCovariantTransferEnabled
                ? "Gaussian-cgs-per-frequency"
                : "not-active",
            grmhdCovariantFrequencySemantics: config.grmhdCovariantTransferEnabled
                ? "nu_emit=nu_obs*q_fluid/q_obs=nu_obs/g-v1"
                : "not-active",
            grmhdCovariantTransferPrecision: config.grmhdCovariantTransferEnabled
                ? "binary32-linear-cgs-hot-domain-coefficients-with-explicit-exclusion-ledgers-and-small-tau-series-v1"
                : "not-active",
            grmhdCovariantObserverScope: config.grmhdCovariantTransferEnabled
                ? "single-instantaneous-observer-fast-light-v1"
                : "not-active",
            grmhdFullSnapshotPaperGradeClaimAllowed: false,
            diskNuObsHz: config.diskNuObsHzArg,
            diskGrmhdDensityScale: config.diskGrmhdDensityScaleArg,
            diskGrmhdBScale: config.diskGrmhdBScaleArg,
            diskGrmhdEmissionScale: config.diskGrmhdEmissionScaleArg,
            diskGrmhdAbsorptionScale: config.diskGrmhdAbsorptionScaleArg,
            diskGrmhdVelScale: config.diskGrmhdVelScaleArg,
            diskGrmhdDebug: config.diskGrmhdDebugName,
            visibleMode: config.visibleModeEnabled && config.diskPhysicsModeID == 3,
            visibleSamples: config.visibleSamplesArg,
            visibleTeffModel: config.visibleTeffModelName,
            visibleTeffT0: config.visibleTeffT0Arg,
            visibleTeffR0Rs: config.visibleTeffR0RsArg,
            visibleTeffP: config.visibleTeffPArg,
            visibleBhMass: config.visibleBhMassArg,
            visibleMdot: config.visibleMdotArg,
            visibleRInRs: config.visibleRInRsArg,
            visiblePhotosphereRhoThreshold: config.photosphereRhoThresholdResolved,
            visiblePolicy: config.visiblePolicyName,
            visibleEmissionModel: config.visibleEmissionModelName,
            visibleSynchAlpha: config.visibleSynchAlphaArg,
            exposureMode: config.exposureModeName,
            exposureEV: config.exposureEVArg,
            diskAtlasEnabled: config.diskAtlasEnabled,
            diskAtlasPath: config.diskAtlasEnabled ? config.diskAtlasPathArg : "",
            diskAtlasWidth: config.diskAtlasWidth,
            diskAtlasHeight: config.diskAtlasHeight,
            diskAtlasTempScale: config.diskAtlasTempScaleArg,
            diskAtlasDensityBlend: config.diskAtlasDensityBlendArg,
            diskAtlasVrScale: config.diskAtlasVrScaleArg,
            diskAtlasVphiScale: config.diskAtlasVphiScaleArg,
            diskAtlasRNormMin: config.diskAtlasRMin,
            diskAtlasRNormMax: config.diskAtlasRMax,
            diskAtlasRNormWarp: config.diskAtlasRWarp,
            rayBundleSSAA: config.rayBundleActive,
            rayBundleJacobian: config.rayBundleJacobianActive,
            tileSize: effectiveTile,
            composeGPU: config.composeGPU,
            downsample: config.downsampleArg,
            outputWidth: outWidth,
            outputHeight: outHeight,
            exposure: Double(composeExposure),
            look: config.composeLook,
            presentationMode: config.presentationModeName,
            cameraModel: config.cameraModelName,
            cameraProfile: config.cameraProfileName,
            cameraProfileJSON: config.cameraProfileJSONPath,
            realismProfile: config.realismProfileName,
            intrinsicSourceContract: config.ksPrimaryCandidateEnabled
                ? "none-source-free-terminal-diagnostic-v1"
                : strictNativePrimitiveSource
                ? "native-harm-primitives-data-only-v1"
                : config.realismProfileID == 7
                    ? "mri-data-only-v1"
                    : "profile-defined-v1",
            proceduralDiskTurbulenceEnabled: !config.ksPrimaryCandidateEnabled
                && !strictNativePrimitiveSource && (
                abs(config.diskTurbulenceArg) > 1.0e-12
                    || abs(config.diskTurbulenceInnerArg) > 1.0e-12
                    || abs(config.diskTurbulenceOuterArg) > 1.0e-12
            ),
            proceduralPrecisionTextureEnabled: !config.ksPrimaryCandidateEnabled
                && !strictNativePrimitiveSource
                && abs(config.diskPrecisionTextureArg) > 1.0e-12,
            proceduralCloudEnabled: !config.ksPrimaryCandidateEnabled
                && !strictNativePrimitiveSource && (
                abs(config.diskCloudCoverageArg) > 1.0e-12
                    || abs(config.diskCloudOpticalDepthArg) > 1.0e-12
            ),
            proceduralPCDEnabled: !config.ksPrimaryCandidateEnabled
                && !strictNativePrimitiveSource
                && config.realismProfileID == 6,
            phenomenologicalAtlasHotSkinEnabled:
                !config.ksPrimaryCandidateEnabled && config.diskAtlasEnabled
                && config.diskAtlasDensityBlendArg > 1.0e-12
                && (config.visibleTeffModelID == 3 || config.visibleTeffModelID == 4)
                && config.realismProfileID != 7,
            cameraPsfSigmaPx: Double(config.cameraPsfSigmaArg),
            cameraReadNoise: Double(config.cameraReadNoiseArg),
            cameraShotNoise: Double(config.cameraShotNoiseArg),
            cameraFlareStrength: Double(config.cameraFlareStrengthArg),
            cameraFNumber: Double(config.cameraFNumberArg),
            cameraISO: Double(config.cameraISOArg),
            cameraShutterSeconds: Double(config.cameraShutterSecondsArg),
            photographicExposureScale: Double(config.photographicExposureScale),
            photographicCalibration: config.photographicCalibrationName,
            cameraLuminanceScale: config.cameraLuminanceScaleArg,
            photometricSaturationLuminance: config.photometricSaturationLuminance,
            motionBlurSamples: config.motionBlurSamplesArg,
            motionBlurTimeLapse: config.motionBlurTimeLapseArg,
            shutterFlowTimeSpan: config.shutterFlowTimeSpan,
            backgroundMode: config.backgroundModeName,
            backgroundStarDensity: Double(config.backgroundStarDensityArg),
            backgroundStarStrength: Double(config.backgroundStarStrengthArg),
            backgroundNebulaStrength: Double(config.backgroundNebulaStrengthArg),
            collisionStride: collisionStride,
            mriEddyVolumeLedger: MriEddyVolumeLedgerV2.make(config: config),
            radiationTableLedger: RadiationTableLedgerV1.make(config: config),
            thinSourceLayerLedger: ThinSourceLayerLedgerV1.make(config: config),
            thinLimbLaw: config.thinLimbLawMode == 1 ? "grey-eddington-mono-v1" : "bolometric-linear-v1"
        )
    }

    static func writeMetadata(
        meta: RenderMeta,
        config: ResolvedRenderConfig,
        outPath: String,
        imageOutPath: String,
        linear32OutPath: String,
        useLinear32Intermediate: Bool,
        discardCollisionOutput: Bool,
        outSize: Int,
        linearOutSize: Int,
        hitCount: Int
    ) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let encodedMeta = try encoder.encode(meta)
        let metaData: Data
        if meta.scienceCertificationRequested {
            guard var object = try JSONSerialization.jsonObject(
                with: encodedMeta
            ) as? [String: Any] else {
                throw NSError(
                    domain: "Blackhole.ScientificOutputTransaction",
                    code: 40,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "failed to construct paper-grade physics metadata",
                    ]
                )
            }
            object["requestedOutputPaths"] = [
                "collision64": config.outPath,
                "hdr32": config.linear32OutPath,
                "image": config.imageOutPath,
            ]
            object["scientificOutputTransaction"] = [
                "schema": ScientificOutputTransaction.schema,
                "runBindingID":
                    config.scientificOutputTransaction?.runBindingID ??
                    "",
                "attemptID":
                    config.scientificOutputTransaction?.attemptID ?? "",
                "custody":
                    "PRIVATE_STAGING_INCOMPLETE_NO_ALIASES",
            ]
            metaData = try JSONSerialization.data(
                withJSONObject: object,
                options: [.prettyPrinted, .sortedKeys]
            )
        } else {
            // Preserve the legacy non-paper-grade metadata encoding byte for
            // byte; staging fields are added only to an admitted run.
            metaData = encodedMeta
        }
        func writePhysicsMetadata(_ data: Data, to url: URL) throws {
            if let transaction = config.scientificOutputTransaction {
                try transaction.writeMetadataArtifactExclusive(
                    data: data,
                    executionPath: url.path
                )
            } else {
                try data.write(to: url, options: .atomic)
            }
        }
        let collisionMetadataPath = outPath + ".json"
        let requestedCollisionMetadataPath = config.outPath + ".json"
        let hdr32MetadataPath = linear32OutPath + ".json"
        let requestedHDR32MetadataPath =
            config.linear32OutPath + ".json"
        if useLinear32Intermediate {
            let collisionMetaURL = URL(
                fileURLWithPath: collisionMetadataPath
            )
            let hdrMetaURL = URL(fileURLWithPath: hdr32MetadataPath)
            if !discardCollisionOutput,
               config.scientificOutputTransaction != nil {
                try writePhysicsMetadata(metaData, to: collisionMetaURL)
            }
            try writePhysicsMetadata(metaData, to: hdrMetaURL)
            print("Saved hdr32 intermediate at:", URL(fileURLWithPath: linear32OutPath).path)
            print("Saved hdr32 intermediate (\(linearOutSize) bytes, hits=\(hitCount))")
            if !discardCollisionOutput,
               config.scientificOutputTransaction != nil {
                print(
                    "Saved collision/hdr provenance at:",
                    collisionMetaURL.path,
                    hdrMetaURL.path
                )
            } else {
                print("Saved hdr provenance at:", hdrMetaURL.path)
            }
        } else if !discardCollisionOutput {
            let metaURL = URL(fileURLWithPath: collisionMetadataPath)
            try writePhysicsMetadata(metaData, to: metaURL)
            print("Saved at:", URL(fileURLWithPath: outPath).path)
            print("Saved collisions.bin (\(outSize) bytes, hits=\(hitCount))")
            print("Saved meta at:", metaURL.path)
        } else if meta.observerWorldlineEnabled {
            // The direct-linear worldline path intentionally elides the
            // collision buffer, but its proper-time/transport provenance is a
            // physics artifact and must not disappear with that optimization.
            let metaURL = URL(fileURLWithPath: collisionMetadataPath)
            try writePhysicsMetadata(metaData, to: metaURL)
            print("Collision output skipped (discard mode), hits=\(hitCount)")
            print("Saved observer worldline meta at:", metaURL.path)
        } else {
            // Every completed image retains exact GPU-binary and function-
            // specialisation provenance even when the collision buffer is
            // intentionally elided by the in-memory compose path. This covers
            // scientific, camera-raw, and interpreted audit reruns uniformly.
            let metaURL = URL(fileURLWithPath: imageOutPath + ".physics.json")
            try writePhysicsMetadata(metaData, to: metaURL)
            print("Collision output skipped (discard mode), hits=\(hitCount)")
            print("Saved render physics meta at:", metaURL.path)
        }
        try writeScientificRenderResult(
            meta: meta,
            config: config,
            outPath: outPath,
            imageOutPath: imageOutPath,
            linear32OutPath: linear32OutPath,
            collisionMetadataPath: collisionMetadataPath,
            requestedCollisionMetadataPath:
                requestedCollisionMetadataPath,
            hdr32MetadataPath: hdr32MetadataPath,
            requestedHDR32MetadataPath:
                requestedHDR32MetadataPath,
            expectedCollisionBytes: outSize,
            expectedHDR32Bytes: linearOutSize
        )
    }

    static func writeExposureDiagnostics(
        config: ResolvedRenderConfig,
        width: Int,
        height: Int,
        solveMode: String,
        resolvedExposure: Float,
        settings: ComposeExposureSolveSettings,
        p50: Float?,
        pHigh: Float?,
        pMid: Float?,
        luminanceSamples: UInt32?,
        luminanceLogMin: Float?,
        luminanceLogMax: Float?,
        cloudQ10: Float?,
        cloudQ90: Float?,
        cloudSamples: UInt32?
    ) throws {
        func finite(_ value: Float?) -> Double? {
            guard let value, value.isFinite else { return nil }
            return Double(value)
        }
        func finiteDouble(_ value: Double?) -> Double? {
            guard let value, value.isFinite else { return nil }
            return value
        }
        func candidateExposure(target: Float, luminance: Float?) -> Double? {
            guard target > 0.0, let luminance, luminance.isFinite, luminance > 0.0 else { return nil }
            return Double(target / max(luminance, settings.pFloor))
        }
        func exposed(_ luminance: Float?) -> Double? {
            guard let luminance, luminance.isFinite, luminance >= 0.0, resolvedExposure.isFinite else { return nil }
            return Double(luminance * resolvedExposure)
        }
        func ratio(_ numerator: Float?, _ denominator: Float?) -> Double? {
            guard
                let numerator, numerator.isFinite,
                let denominator, denominator.isFinite,
                numerator > 0.0, denominator > 0.0
            else { return nil }
            return Double(numerator / denominator)
        }
        func stops(_ ratio: Double?) -> Double? {
            guard let ratio, ratio.isFinite, ratio > 0.0 else { return nil }
            return log2(ratio)
        }
        func pow10Finite(_ value: Float?) -> Double? {
            guard let value, value.isFinite else { return nil }
            return pow(10.0, Double(value))
        }

        let highExposure = candidateExposure(target: settings.targetWhite, luminance: pHigh)
        let midExposure = (settings.midQuantile > 0.0 && settings.targetMid > 0.0)
            ? candidateExposure(target: settings.targetMid, luminance: pMid)
            : nil
        let resolvedExposureValue = finite(resolvedExposure)
        let effectiveMidBoost = (settings.midQuantile > 0.0)
            ? finiteDouble(resolvedExposureValue.flatMap { resolved in
                guard let highExposure, highExposure > 0.0 else { return nil }
                return resolved / highExposure
            })
            : nil
        let exposureDriver: String = {
            if !config.autoExposureEnabled { return "manual_or_fixed" }
            guard highExposure != nil else { return "auto_no_luminance_samples" }
            guard midExposure != nil, settings.midQuantile > 0.0 else { return "high_quantile" }
            guard let effectiveMidBoost else { return "high_quantile" }
            if effectiveMidBoost > 1.0001 {
                if effectiveMidBoost >= Double(settings.maxExposureBoost) * 0.999 {
                    return "mid_quantile_capped"
                }
                return "mid_quantile"
            }
            return "high_quantile"
        }()

        let pHighRatio = ratio(pHigh, p50)
        let pMidRatio = ratio(pMid, p50)

        let diagnostics = ExposureDiagnostics(
            version: "interpreter_exposure_v2",
            layer: "interpreter",
            imagePath: config.imageOutPath,
            width: width,
            height: height,
            presentationMode: config.presentationModeName,
            look: config.composeLook,
            cameraModel: config.cameraModelName,
            cameraProfile: config.cameraProfileName,
            realismProfile: config.realismProfileName,
            autoExposure: config.autoExposureEnabled,
            exposureMode: config.exposureModeName,
            exposureEV: config.exposureEVArg,
            cameraFNumber: Double(config.cameraFNumberArg),
            cameraISO: Double(config.cameraISOArg),
            cameraShutterSeconds: Double(config.cameraShutterSecondsArg),
            cameraReadNoise: Double(config.cameraReadNoiseArg),
            cameraShotNoise: Double(config.cameraShotNoiseArg),
            photographicExposureScale: config.exposureModeID == 2 ? finite(config.photographicExposureScale) : nil,
            photographicCalibration: config.exposureModeID == 2 ? config.photographicCalibrationName : nil,
            cameraLuminanceScale: config.exposureModeID == 2 ? finiteDouble(config.cameraLuminanceScaleArg) : nil,
            photometricSaturationLuminance: config.exposureModeID == 2 ? finiteDouble(config.photometricSaturationLuminance) : nil,
            baseExposure: finite(config.composeExposureBase),
            resolvedExposure: finite(resolvedExposure),
            solveMode: solveMode,
            targetWhite: finite(settings.targetWhite),
            highQuantile: finite(settings.highQuantile),
            pHigh: finite(pHigh),
            midQuantile: settings.midQuantile > 0.0 ? finite(settings.midQuantile) : nil,
            targetMid: settings.targetMid > 0.0 ? finite(settings.targetMid) : nil,
            pMid: settings.midQuantile > 0.0 ? finite(pMid) : nil,
            maxExposureBoost: settings.maxExposureBoost > 1.0 ? finite(settings.maxExposureBoost) : nil,
            pFloor: finite(settings.pFloor),
            p50: finite(p50),
            highExposureCandidate: highExposure,
            midExposureCandidate: midExposure,
            resolvedExposureEV: resolvedExposure > 0.0 ? finiteDouble(log2(Double(resolvedExposure))) : nil,
            effectiveMidBoost: effectiveMidBoost,
            maxMidBoost: settings.maxExposureBoost > 1.0 ? finite(settings.maxExposureBoost) : nil,
            exposureDriver: exposureDriver,
            exposedP50: exposed(p50),
            exposedPHigh: exposed(pHigh),
            exposedPMid: settings.midQuantile > 0.0 ? exposed(pMid) : nil,
            pHighOverP50: pHighRatio,
            pHighStopsOverP50: stops(pHighRatio),
            pMidOverP50: settings.midQuantile > 0.0 ? pMidRatio : nil,
            pMidStopsOverP50: settings.midQuantile > 0.0 ? stops(pMidRatio) : nil,
            luminanceSamples: luminanceSamples,
            luminanceLogMin: finite(luminanceLogMin),
            luminanceLogMax: finite(luminanceLogMax),
            luminanceHistogramMin: pow10Finite(luminanceLogMin),
            luminanceHistogramMax: pow10Finite(luminanceLogMax),
            cloudQ10: finite(cloudQ10),
            cloudQ90: finite(cloudQ90),
            cloudSamples: cloudSamples,
            presentationLayers: ExposurePresentationLayersV1(config: config)
        )
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let data = try encoder.encode(diagnostics)
        let path =
            config.executionImageOutPath + ".exposure_debug.json"
        if let transaction = config.scientificOutputTransaction {
            try transaction.writeMetadataArtifactExclusive(
                data: data,
                executionPath: path
            )
        } else {
            try data.write(to: URL(fileURLWithPath: path))
        }
        print("Saved exposure debug at:", URL(fileURLWithPath: path).path)
    }
}

/// Background image writer with at most `maxPending` frames queued (each
/// holds one 8-bit RGB frame, 25 MB at 4K).  `submit` blocks when the queue is
/// full and rethrows the first earlier write failure; `drain` waits for every
/// queued image and rethrows it too.
final class AsyncImageWriter: @unchecked Sendable {
    private let queue = DispatchQueue(label: "blackhole.image-writer", qos: .userInitiated,
                                      autoreleaseFrequency: .workItem)
    private let slots: DispatchSemaphore
    private let group = DispatchGroup()
    private let lock = NSLock()
    private var firstError: Error?

    init(maxPending: Int) {
        slots = DispatchSemaphore(value: max(maxPending, 1))
    }

    private func check() throws {
        lock.lock(); let e = firstError; lock.unlock()
        if let e { throw e }
    }

    func submit(path: String, width: Int, height: Int, rgb: [UInt8]) throws {
        try submitWork { try RenderOutputs.writeImageNow(path: path, width: width, height: height, rgb: rgb) }
    }

    /// Runs `work` on the writer's serial queue (same bound and error rules).
    func submitWork(_ work: @escaping () throws -> Void) throws {
        try check()
        slots.wait()
        group.enter()
        queue.async { [self] in
            defer { slots.signal(); group.leave() }
            do {
                try work()
            } catch {
                lock.lock(); if firstError == nil { firstError = error }; lock.unlock()
            }
        }
    }

    /// Runs `work` after everything submitted so far, unless a write failed.
    /// It takes no slot, so it does not hold back the next submission.
    func afterWrites(_ work: @escaping () -> Void) {
        queue.async(group: group) { [self] in
            if (try? check()) != nil { work() }
        }
    }

    func drain() throws {
        group.wait()
        try check()
    }
}

/// ffmpeg subprocess that encodes raw 16-bit RGB frames (rgb48le on stdin)
/// into HEVC 10-bit 4:2:0 (libx265, BT.709 matrix and tags).  The renderer's
/// display encoding is gamma 2.2, which SDR players treat as BT.709.  Frames
/// are written on the sweep's AsyncImageWriter queue, so stdin writes stay in
/// frame order and overlap the next frame's compose.
final class VideoEncoderPipe: @unchecked Sendable {
    let path: String
    let fps: Double
    let crf: Int
    /// HDR10: Rec.2020 / ST 2084 tags and mastering metadata (peak cd/m2).
    var hdrPeak: Double? = nil
    private let writer: AsyncImageWriter
    private var process: Process?
    private var stdin: FileHandle?
    private var size: (Int, Int)?
    private(set) var frames = 0

    init(path: String, fps: Double, crf: Int, writer: AsyncImageWriter) {
        self.path = path; self.fps = fps; self.crf = crf; self.writer = writer
    }

    static func ffmpegPath() throws -> String {
        if let p = ProcessInfo.processInfo.environment["BH_FFMPEG"], !p.isEmpty { return p }
        for p in ["/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg"]
            where FileManager.default.isExecutableFile(atPath: p) { return p }
        throw NSError(domain: "Blackhole", code: 3, userInfo: [
            NSLocalizedDescriptionKey: "--video-out needs ffmpeg (set BH_FFMPEG or install it at /opt/homebrew/bin/ffmpeg)"])
    }

    private func start(width: Int, height: Int) throws {
        signal(SIGPIPE, SIG_IGN)  // a dead encoder must surface as a write error, not kill the render
        try Resources.ensureParentDirectory(path)
        let p = Process()
        p.executableURL = URL(fileURLWithPath: try Self.ffmpegPath())
        let matrix: String, x265Color: String, tags: [String]
        if let peak = hdrPeak {
            // HDR10: the frames are already Rec.2020 primaries + PQ code values.
            let maxL = Int((peak * 10000).rounded())
            matrix = "bt2020nc"
            x265Color = "colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:range=limited:hdr10=1:hdr10-opt=1:repeat-headers=1" +
                ":master-display=G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)L(\(maxL),1)" +
                ":max-cll=\(Int(peak.rounded())),\(Int((peak * 0.4).rounded()))"
            tags = ["-color_primaries", "bt2020", "-color_trc", "smpte2084", "-colorspace", "bt2020nc"]
        } else {
            matrix = "bt709"
            x265Color = "colorprim=bt709:transfer=bt709:colormatrix=bt709:range=limited"
            tags = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
        }
        p.arguments = [
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", "\(width)x\(height)",
            "-framerate", String(format: "%.6g", fps), "-i", "-",
            "-vf", "scale=out_color_matrix=\(matrix):out_range=tv",
            "-c:v", "libx265", "-preset", "slow", "-crf", "\(crf)",
            "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1",
            "-x265-params", "log-level=error:" + x265Color,
        ] + tags + ["-color_range", "tv", "-movflags", "+faststart", path]
        let pipe = Pipe()
        p.standardInput = pipe
        try p.run()
        process = p
        stdin = pipe.fileHandleForWriting
        size = (width, height)
        print("video-out: ffmpeg HEVC 10-bit \(hdrPeak != nil ? "HDR10 PQ" : "SDR BT.709") \(width)x\(height) @ \(fps) fps crf \(crf) -> \(path)")
    }

    func submit(width: Int, height: Int, rgb16: [UInt16]) throws {
        if size == nil { try start(width: width, height: height) }
        guard size! == (width, height) else {
            throw NSError(domain: "Blackhole", code: 3, userInfo: [
                NSLocalizedDescriptionKey: "--video-out frame \(width)x\(height) differs from the first frame"])
        }
        frames += 1
        let handle = stdin!
        try writer.submitWork {
            // rgb48le: the host is little-endian, so the samples go out as stored.
            let data = rgb16.withUnsafeBufferPointer { Data(buffer: $0) }
            try handle.write(contentsOf: data)
        }
    }

    /// Waits for queued frames, closes stdin and checks ffmpeg's exit status.
    func finish() throws {
        try writer.drain()
        guard let process, let stdin else { return }
        try stdin.close()
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            throw NSError(domain: "Blackhole", code: 3, userInfo: [
                NSLocalizedDescriptionKey: "--video-out: ffmpeg exited with status \(process.terminationStatus)"])
        }
        print("video-out: \(frames) frames -> \(path)")
    }
}
