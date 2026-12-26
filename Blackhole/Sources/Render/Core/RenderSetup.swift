import Foundation
import Metal
import CryptoKit

struct RenderRuntime {
    let device: MTLDevice
    let queue: MTLCommandQueue
    let metalLibraryPath: String
    let metalLibrarySHA256: String
    let metalLibraryLoadPolicy: String
    let productPairPolicy: String
    let productPairManifestSHA256: String
    let rendererSourceFileCount: Int
    let rendererSourceAggregateSHA256: String
    let metalFunctionConstantMetric: Int32
    let metalFunctionConstantPhysicsMode: UInt32
    let metalFunctionConstantVisibleMode: UInt32
    let metalFunctionConstantTraceDebugOff: UInt32
    let metalFunctionConstantGRMHDWeightMode: UInt32
    let metalFunctionConstantVisibleEmissionMode: UInt32
    let metalFunctionConstantCovariantGRMHDRT: UInt32
    let metalFunctionConstantKerrChart: UInt32
    let metalFunctionConstantPixelFilter: UInt32
    let metalFunctionConstantBoxLight: UInt32
    let mriPreviewEyeCompose: Bool
    let collisionTraceKernelName: String
    let linearTraceKernelName: String
    let rayBundleActive: Bool
    let diskVolumeFormat: UInt32
    let diskVolumeDimensions: SIMD3<UInt32>
    let diskVolume0SHA256: String
    let diskVolume1SHA256: String
    let grmhdMetadataSHA256: String
    let grmhdPhysicalUnitsPayloadSHA256: String
    let grmhdNativeGridPayloadSHA256: String
    let diskAtlasTex: MTLTexture
    /// Per-frame mri-eddy mode table; when set, `diskAtlasTex` is its texture.
    let mriEddyModeTable: MriEddyModeTableV1?
    let diskVol0Tex: MTLTexture
    let diskVol1Tex: MTLTexture
    let tracePipeline: MTLComputePipelineState
    let traceLinearPipeline: MTLComputePipelineState
    let composePipeline: MTLComputePipelineState
    let composeLinearPipeline: MTLComputePipelineState
    let composeLinearTilePipeline: MTLComputePipelineState
    let composeBHLinearPipeline: MTLComputePipelineState
    let composeBHLinearTilePipeline: MTLComputePipelineState
    let cloudHistPipeline: MTLComputePipelineState
    let cloudHistLinearPipeline: MTLComputePipelineState
    let lumHistPipeline: MTLComputePipelineState
    let lumHistLinearPipeline: MTLComputePipelineState
    let lumHistLinearTileCloudPipeline: MTLComputePipelineState
    let solveCloudStatsPipeline: MTLComputePipelineState
    let solveExposurePipeline: MTLComputePipelineState
    let composePyrBuild0Pipeline: MTLComputePipelineState
    let composePyrDownPipeline: MTLComputePipelineState
    let composePyrUpAddPipeline: MTLComputePipelineState
    let composeDiffractionFarPipeline: MTLComputePipelineState
    let composeCameraExposePipeline: MTLComputePipelineState?
    let mriAtlasSourceRefreshPipeline: MTLComputePipelineState?
    let compiledTraceKind: TraceKernelKind?
    let grmhdUnitsReadbackPipeline: MTLComputePipelineState?
    let observerWorldlineReadbackPipeline: MTLComputePipelineState?
    let ksObserverWorldlineReadbackPipeline: MTLComputePipelineState?
}

enum RenderSetup {
    private struct LoadedMetalLibrary {
        let library: MTLLibrary
        let path: String
        let sha256: String
        let loadPolicy: String
        let productPairPolicy: String
        let productPairManifestSHA256: String
        let rendererSourceFileCount: Int
        let rendererSourceAggregateSHA256: String
    }

    private static func sha256Hex(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func abiSHA256<T>(_ value: T) -> String {
        var copy = value
        return withUnsafeBytes(of: &copy) { sha256Hex(Data($0)) }
    }

    /// Resolve one concrete metallib and load that exact file.  Although
    /// `makeDefaultLibrary()` resolves the main-bundle library for the normal
    /// Xcode product, it does not expose the selected path or digest.  A
    /// scientific render binds its evidence to one named, hashed GPU binary.
    private static func loadMetalLibrary(
        device: MTLDevice,
        config: ResolvedRenderConfig,
        packedParams: PackedParams
    ) throws -> LoadedMetalLibrary {
        let environment = ProcessInfo.processInfo.environment
        let explicitPath = environment["BH_METALLIB_PATH"]?.trimmingCharacters(in: .whitespacesAndNewlines)

        let selected: (url: URL, policy: String)
        if let explicitPath, !explicitPath.isEmpty {
            guard NSString(string: explicitPath).isAbsolutePath else {
                fail("BH_METALLIB_PATH must be absolute so the selected GPU binary is independent of the working directory")
            }
            selected = (
                URL(fileURLWithPath: explicitPath),
                "environment-explicit-v1"
            )
        } else if let executableURL = Bundle.main.executableURL?.resolvingSymlinksInPath() {
            let adjacent = executableURL.deletingLastPathComponent()
                .appendingPathComponent("default.metallib", isDirectory: false)
            if FileManager.default.fileExists(atPath: adjacent.path) {
                selected = (adjacent, "executable-adjacent-v1")
            } else if let bundled = Bundle.main.url(
                forResource: "default", withExtension: "metallib"
            ) {
                selected = (bundled, "main-bundle-resource-v1")
            } else {
                fail("failed to locate an explicit default.metallib beside the executable or in Bundle.main")
            }
        } else if let bundled = Bundle.main.url(
            forResource: "default", withExtension: "metallib"
        ) {
            selected = (bundled, "main-bundle-resource-v1")
        } else {
            fail("failed to resolve the executable or a bundled default.metallib")
        }

        let url = selected.url.standardizedFileURL.resolvingSymlinksInPath()
        var isDirectory: ObjCBool = false
        guard FileManager.default.fileExists(atPath: url.path, isDirectory: &isDirectory),
              !isDirectory.boolValue else {
            fail("explicit Metal library is missing or not a regular file: \(url.path)")
        }

        let bytes: Data
        let productPairPolicy: String
        let productPairManifestSHA256: String
        let rendererSourceFileCount: Int
        let rendererSourceAggregateSHA256: String
        if (config.scientificAdmission.requested ||
            config.ksPrimaryCandidateEnabled) &&
            selected.policy != RendererProductPairContract.metalLibraryLoadPolicy {
            let owner = config.ksPrimaryCandidateEnabled
                ? "cartesian-ks-candidate"
                : "paper-grade admission"
            fail(
                "\(owner) requires the executable-adjacent manifest-bound " +
                "safe-precise renderer product pair"
            )
        }
        if selected.policy == RendererProductPairContract.metalLibraryLoadPolicy {
            guard let executableURL = Bundle.main.executableURL else {
                fail("failed to resolve executable for adjacent renderer product-pair validation")
            }
            let verified: VerifiedRendererProductPair
            do {
                verified = try RendererProductPairVerifier.verifyAdjacent(
                    executableURL: executableURL
                )
            } catch {
                fail("adjacent renderer product-pair validation failed: \(error.localizedDescription)")
            }
            guard verified.metalLibraryURL == url else {
                fail("manifest-bound Metal library path does not match the selected adjacent library")
            }
            if config.scientificAdmission.requested {
                do {
                    try ScientificAdmissionVerifier.revalidateAtMetalLoad(
                        config: config,
                        packedParams: packedParams,
                        pair: verified
                    )
                } catch {
                    fail(
                        "paper-grade admission revalidation at Metal load failed: " +
                        error.localizedDescription
                    )
                }
            }
            bytes = verified.metalLibraryData
            productPairPolicy = verified.manifest.productPairPolicy
            productPairManifestSHA256 = verified.manifestSHA256
            rendererSourceFileCount = verified.manifest.sourceFileCount
            rendererSourceAggregateSHA256 =
                verified.manifest.sourceAggregateSHA256
        } else {
            do {
                bytes = try Data(contentsOf: url, options: .mappedIfSafe)
            } catch {
                fail("failed to read explicit Metal library \(url.path): \(error.localizedDescription)")
            }
            productPairPolicy = "not-applicable-explicit-or-bundle-v1"
            productPairManifestSHA256 = ""
            rendererSourceFileCount = 0
            rendererSourceAggregateSHA256 = ""
        }
        guard !bytes.isEmpty else {
            fail("explicit Metal library is empty: \(url.path)")
        }
        let digest = sha256Hex(bytes)
        let dispatchBytes: DispatchData = bytes.withUnsafeBytes {
            DispatchData(bytes: $0)
        }

        let library: MTLLibrary
        do {
            // Load the same immutable byte sequence that was hashed above.
            // This closes the hash-then-reopen TOCTOU gap of URL-based loading.
            library = try device.makeLibrary(data: dispatchBytes)
        } catch {
            fail("failed to load explicit Metal library \(url.path): \(error.localizedDescription)")
        }
        return LoadedMetalLibrary(
            library: library,
            path: url.path,
            sha256: digest,
            loadPolicy: selected.policy,
            productPairPolicy: productPairPolicy,
            productPairManifestSHA256: productPairManifestSHA256,
            rendererSourceFileCount: rendererSourceFileCount,
            rendererSourceAggregateSHA256: rendererSourceAggregateSHA256
        )
    }

    private static func observerWorldlineTraceKernelName(
        _ config: ResolvedRenderConfig
    ) -> String {
        if config.ksPrimaryCandidateEnabled {
            return "renderBHKSCartesianPrimaryCandidateLinearGlobal"
        }
        // Even the tau=0 instantaneous case consumes the actual schedule. This
        // keeps buffer-6/7 validation and terminal accounting active and avoids
        // a special-case path that could hide a stale or malformed upload.
        return config.observerWorldlineEnabled
            ? "renderBHWorldlineLinearGlobal"
            : "renderBHLinearGlobal"
    }

    private static func metricSpecialization(_ config: ResolvedRenderConfig) -> Int32 {
        // The opt-in Cartesian-KS candidate owns its chart even at chi=0.
        // Keeping FC_METRIC=Kerr makes the Schwarzschild limit part of the
        // same signed-spin corpus instead of silently dispatching metadata
        // and compose specialization through the legacy Schwarzschild path.
        if config.ksPrimaryCandidateEnabled {
            return 1
        }
        // Kerr chi=0 is intentionally evolved in the regular Schwarzschild
        // chart, so the compile-time constant records that resolved chart.
        return (config.metricArg != 0 && config.spinArg == 0.0)
            ? 0 : config.metricArg
    }

    private static func visibleModeSpecialization(_ config: ResolvedRenderConfig) -> UInt32 {
        UInt32((config.diskPhysicsModeID == 3 && config.visibleModeEnabled) ? 1 : 0)
    }

    private static func covariantGRMHDRTSpecialization(_ config: ResolvedRenderConfig) -> UInt32 {
        UInt32(config.grmhdCovariantTransferEnabled ? 1 : 0)
    }

    /// FC_KERR_CHART: 1 = Boyer-Lindquist, 2 = Kerr-Schild, for a Kerr render
    /// with spin != 0 on the classic or bundle trace kernels; 0 (chart decided
    /// per ray from Params) otherwise.  The kernel fails closed if Params
    /// disagree.  BH_KERR_CHART_FC=runtime keeps the per-ray choice.
    static let kerrChartRuntimeOverride =
        ProcessInfo.processInfo.environment["BH_KERR_CHART_FC"] == "runtime"

    private static func pixelFilterSpecialization(_ config: ResolvedRenderConfig) -> UInt32 {
        config.ksVolumeAspect > 0 && config.ksVolumeDetailFilter > 0 ? 1 : 0
    }

    private static func boxLightSpecialization(_ config: ResolvedRenderConfig) -> UInt32 {
        config.boxLight == nil ? 0 : 1
    }

    private static func kerrChartSpecialization(_ config: ResolvedRenderConfig) -> UInt32 {
        guard !kerrChartRuntimeOverride,
              !config.ksPrimaryCandidateEnabled,
              metricSpecialization(config) != 0,
              Float(config.spinArg) != 0 else {
            return 0
        }
        return config.kerrChartMode == 1 ? 2 : 1
    }

    private static func traceDebugOffSpecialization(
        _ config: ResolvedRenderConfig
    ) -> UInt32 {
        // IDs 68/69 are read-only ledgers embedded in the production
        // covariant trace. They intentionally reuse FC_TRACE_DEBUG_OFF=1 so
        // toggling the ledger does not compile or execute a different
        // geodesic/transfer specialization. Generic diagnostic maps retain
        // the historical FC_TRACE_DEBUG_OFF=0 path.
        switch config.diskGrmhdDebugID {
        case 0, 68, 69:
            return 1
        default:
            return 0
        }
    }

    private static func near(_ value: Float, _ expected: Float, tolerance: Float = 1.0e-6) -> Bool {
        value.isFinite && abs(value - expected) <= tolerance
    }

    private static func near(_ value: Double, _ expected: Double, tolerance: Double = 1.0e-9) -> Bool {
        value.isFinite && abs(value - expected) <= tolerance
    }

    /// Branch-elision contracts must not use the general approximate-equality
    /// tolerance. The generic sensor path activates when its accumulated sigma
    /// exceeds 1e-8, so a seemingly negligible 5e-7 value is observably active
    /// there and must select the generic pipeline rather than be discarded by
    /// the dedicated MRI compose kernel.
    private static func exactlyZero(_ value: Float) -> Bool {
        value.isFinite && value == 0.0
    }

    private static func near(
        _ value: SIMD4<Float>,
        _ expected: SIMD4<Float>,
        tolerance: Float = 1.0e-6
    ) -> Bool {
        near(value.x, expected.x, tolerance: tolerance) &&
        near(value.y, expected.y, tolerance: tolerance) &&
        near(value.z, expected.z, tolerance: tolerance) &&
        near(value.w, expected.w, tolerance: tolerance)
    }

    /// The dedicated MRI eye compose kernel is deliberately narrower than a
    /// normal camera preset. Every field whose inactive generic branch was
    /// removed is checked here on the host before pipeline selection. Preview
    /// reconfiguration compares this decision with the warm runtime and fails
    /// closed if any field leaves the contract.
    private static func mriPreviewEyeComposeContract(_ config: ResolvedRenderConfig) -> Bool {
#if PREVIEW_FAST_MATH
        let identityR = SIMD4<Float>(1, 0, 0, 0)
        let identityG = SIMD4<Float>(0, 1, 0, 0)
        let identityB = SIMD4<Float>(0, 0, 1, 0)
        return
            config.composeGPU &&
            config.gpuFullCompose &&
            config.autoExposureEnabled &&
            config.exposureModeID == 0 &&
            config.diskPhysicsModeID == 0 &&
            !config.visibleModeEnabled &&
            config.visibleTeffModelID == 3 &&
            config.diskModelResolved == "atlas" &&
            config.diskAtlasEnabled &&
            config.diskNoiseModel == 0 &&
            config.realismProfileID == 7 &&
            config.composeAnalysisMode == 0 &&
            config.presentationModeID == 2 &&
            config.composeLookID == 6 &&
            config.cameraModelID == 3 &&
            config.composeCameraModelID == 3 &&
            config.cameraProfileID == 0 &&
            config.cameraProfileJSONPath.isEmpty &&
            config.eyePhotometricEnabled &&
            near(config.cameraPsfSigmaArg, 0.38) &&
            near(config.composeCameraPsfSigmaArg, 0.38) &&
            exactlyZero(config.cameraReadNoiseArg) &&
            exactlyZero(config.cameraShotNoiseArg) &&
            near(config.cameraFlareStrengthArg, 0.0) &&
            exactlyZero(config.composeCameraReadNoiseArg) &&
            exactlyZero(config.composeCameraShotNoiseArg) &&
            near(config.composeCameraFlareStrengthArg, 0.0) &&
            !config.cameraPhotonNoiseEnabled &&
            near(config.cameraPhotonParams, .zero) &&
            near(config.cameraDiffractionParams, .zero) &&
            near(config.cameraNoiseParams, .zero) &&
            near(config.cameraSceneR, identityR) &&
            near(config.cameraSceneG, identityG) &&
            near(config.cameraSceneB, identityB) &&
            near(config.cameraDisplayR, identityR) &&
            near(config.cameraDisplayG, identityG) &&
            near(config.cameraDisplayB, identityB) &&
            near(config.cameraSensorParams, SIMD4<Float>(1, 0, 0, 0)) &&
            near(config.cameraColorParams, SIMD4<Float>(1, 0, 8, 4.35), tolerance: 2.0e-5) &&
            config.cameraFlags == 7 &&
            near(config.cameraFNumberArg, 8.0) &&
            near(config.cameraISOArg, 100.0) &&
            near(config.cameraShutterSecondsArg, 1.0 / 60.0, tolerance: 1.0e-7) &&
            near(config.cameraGlareParams.y, 0.08) &&
            near(config.cameraGlareParams.z, 2.0) &&
            near(config.cameraGlareParams.w, 0.55) &&
            config.cameraGlareParams.x.isFinite &&
            config.cameraGlareParams.x > 0.0 &&
            near(config.composeDitherArg, 0.75) &&
            near(config.eyeNDArg, -1.0) &&
            near(config.eyeAdaptationArg, -1.0) &&
            near(config.eyeTargetLuminanceArg, 8000.0) &&
            near(config.eyeWhiteMultipleArg, 8.0) &&
            config.backgroundModeID == 0 &&
            near(config.backgroundStarDensityArg, 0.0) &&
            near(config.backgroundStarStrengthArg, 0.0) &&
            near(config.backgroundNebulaStrengthArg, 0.0) &&
            !config.diskPrecisionCloudsEnabled &&
            near(config.diskPrecisionTextureArg, 0.0) &&
            near(config.diskCloudCoverageArg, 0.0) &&
            near(config.diskCloudOpticalDepthArg, 0.0) &&
            near(config.diskTurbulenceArg, 0.0)
#else
        return false
#endif
    }

    /// A cached profile-7 frame retains only fixed geodesic transport. Atlas
    /// playback may update the two intrinsic source lanes in CollisionInfo64,
    /// but no camera, metric, integrator, geometry, kinematics, or observer
    /// state is allowed to reuse that transport after it changes. Renderer.serve
    /// enforces those invalidations; this gate ensures the required full-frame
    /// ABI and source model are present before the refresh kernel is compiled.
    private static func mriAtlasTransportCacheContract(
        _ config: ResolvedRenderConfig,
        _ params: PackedParams,
        _ flags: RenderExecutionFlags,
        _ policy: RenderResourcePolicy
    ) -> Bool {
        return config.realismProfileID == 7 &&
        config.diskPhysicsModeID == 0 &&
        !config.visibleModeEnabled &&
        (config.visibleTeffModelID == 3 || config.visibleTeffModelID == 4) &&
        config.diskModelResolved == "atlas" &&
        config.diskAtlasEnabled &&
        // Atlas-stack playback, or a mode-4 mosaic-time library whose T_eff
        // factor is synthesised at each record's emission time.
        ((config.diskAtlasStackFrames.count >= 2 &&
          config.diskAtlasStackFrames.count == config.diskAtlasStackTimes.count) ||
         params.diskAtlasMode == 4) &&
        config.diskAtlasDensityBlendArg > 1.0e-6 &&
        params.diskAtlasMode != 0 &&
        params.diskAtlasWidth > 1 &&
        params.diskAtlasHeight > 1 &&
        config.taaSamplesArg == 1 &&
        !config.rayBundleActive &&
        !config.observerWorldlineEnabled &&
        flags.effectiveUseInMemoryCollisions &&
        !flags.effectiveUseDirectLinear &&
        !flags.effectiveUseLinear32Intermediate
    }

    static func validateWarmRuntimeSpecialization(
        config: ResolvedRenderConfig,
        params: PackedParams,
        runtime: RenderRuntime
    ) throws {
        let valuesMatch =
            params.metric == config.metricArg &&
            params.diskPhysicsMode == config.diskPhysicsModeID &&
            metricSpecialization(config) == runtime.metalFunctionConstantMetric &&
            config.diskPhysicsModeID == runtime.metalFunctionConstantPhysicsMode &&
            visibleModeSpecialization(config) == runtime.metalFunctionConstantVisibleMode &&
            traceDebugOffSpecialization(config) ==
                runtime.metalFunctionConstantTraceDebugOff &&
            config.grmhdSmoothWeightModeID == runtime.metalFunctionConstantGRMHDWeightMode &&
            config.visibleEmissionModelID == runtime.metalFunctionConstantVisibleEmissionMode &&
            covariantGRMHDRTSpecialization(config) ==
                runtime.metalFunctionConstantCovariantGRMHDRT &&
            kerrChartSpecialization(config) == runtime.metalFunctionConstantKerrChart &&
            pixelFilterSpecialization(config) == runtime.metalFunctionConstantPixelFilter &&
            boxLightSpecialization(config) == runtime.metalFunctionConstantBoxLight &&
            config.rayBundleActive == runtime.rayBundleActive &&
            mriPreviewEyeComposeContract(config) == runtime.mriPreviewEyeCompose &&
            config.diskVolumeFormatArg == runtime.diskVolumeFormat &&
            SIMD3<UInt32>(
                UInt32(config.diskVolumeR), UInt32(config.diskVolumePhi),
                UInt32(config.diskVolumeZ)
            ) == runtime.diskVolumeDimensions &&
            sha256Hex(config.diskVolume0Data) == runtime.diskVolume0SHA256 &&
            sha256Hex(config.diskVolume1Data) == runtime.diskVolume1SHA256 &&
            config.grmhdPhysicalUnitsMetadataSHA256 == runtime.grmhdMetadataSHA256 &&
            abiSHA256(config.grmhdPhysicalUnitsV1) ==
                runtime.grmhdPhysicalUnitsPayloadSHA256 &&
            abiSHA256(config.grmhdNativeGridV1) ==
                runtime.grmhdNativeGridPayloadSHA256 &&
            config.grmhdNativeRendererSourceFileCount ==
                runtime.rendererSourceFileCount &&
            config.grmhdNativeRendererSourceAggregateSHA256 ==
                runtime.rendererSourceAggregateSHA256
        guard valuesMatch else {
            throw NSError(
                domain: "Blackhole",
                code: 142,
                userInfo: [NSLocalizedDescriptionKey:
                    "warm reconfig changed a Metal specialization or immutable disk product (format/dimensions/volume hashes/metadata/buffer5/buffer8); restart the render runtime"]
            )
        }
    }

    static func prepare(config: ResolvedRenderConfig, params: PackedParams) throws -> RenderRuntime {
        guard params.metric == config.metricArg,
              params.diskPhysicsMode == config.diskPhysicsModeID else {
            fail("PackedParams metric/physics mode does not match the resolved render configuration")
        }
        if config.grmhdPhysicalUnitsCalibrated {
            guard GRMHDPhysicalUnitsNormalizationBasis.name(
                for: config.grmhdPhysicalUnitsV1.header.z
            ) != nil,
            GRMHDPhysicalUnitsNormalizationBasis.scalarContractValid(
                config.grmhdPhysicalUnitsV1
            ) else {
                fail("calibrated GRMHD buffer-5 payload violates its normalization-basis contract")
            }
        }
        if config.grmhdCovariantTransferEnabled {
            let requiredUnitFlags = GRMHDPhysicalUnitsFlags.valid |
                GRMHDPhysicalUnitsFlags.calibrated |
                GRMHDPhysicalUnitsFlags.volumeSHA256Verified |
                GRMHDPhysicalUnitsFlags.metadataPathBound |
                GRMHDPhysicalUnitsFlags.diagnosticOnly |
                GRMHDPhysicalUnitsFlags.scaleBridgeConsumedByMetal
            let exactVectorFlag =
                (config.grmhdPhysicalUnitsV1.header.z &
                    GRMHDPhysicalUnitsFlags.exactPrimitiveVectors) != 0
            let nativePrimitiveFlag =
                (config.grmhdPhysicalUnitsV1.header.z &
                    GRMHDPhysicalUnitsFlags.runtimeNativePrimitiveSampling) != 0
            let requiredNativeGridFlags = GRMHDNativeGridFlags.valid |
                GRMHDNativeGridFlags.fmks |
                GRMHDNativeGridFlags.sphericalKS |
                GRMHDNativeGridFlags.uniformSingleLevel |
                GRMHDNativeGridFlags.periodicX3 |
                GRMHDNativeGridFlags.fastLight |
                GRMHDNativeGridFlags.primitiveFirstClosure |
                GRMHDNativeGridFlags.metadataSHA256Bound
            let nativeGrid = config.grmhdNativeGridV1
            let nativeRepresentationValid =
                config.diskVolumeFormatArg == 2 &&
                config.grmhdRuntimeNativePrimitiveSampling &&
                nativePrimitiveFlag && !exactVectorFlag &&
                nativeGrid.header.x == 1 && nativeGrid.header.y == 128 &&
                nativeGrid.header.w == GRMHDNativeGridProvenanceKind.metadataAndVolumeSHA256 &&
                (nativeGrid.header.z & requiredNativeGridFlags) == requiredNativeGridFlags &&
                nativeGrid.layout.x == UInt32(config.diskVolumeZ) &&
                nativeGrid.layout.y == UInt32(config.diskVolumePhi) &&
                nativeGrid.layout.z == UInt32(config.diskVolumeR) &&
                nativeGrid.layout.w == 1
            let derivedRepresentationValid =
                config.diskVolumeFormatArg == 1 &&
                !config.grmhdRuntimeNativePrimitiveSampling &&
                !nativePrimitiveFlag && exactVectorFlag &&
                config.grmhdExactPrimitiveVectors &&
                config.grmhdFinitePositiveThetaeField &&
                config.grmhdThetaeMinimum.isFinite &&
                config.grmhdThetaeMinimum > 0.0 &&
                config.grmhdThetaeMaximum.isFinite &&
                config.grmhdThetaeMaximum >= config.grmhdThetaeMinimum
            guard config.diskPhysicsModeID == 3,
                  metricSpecialization(config) == 1,
                  config.spinArg != 0.0,
                  config.grmhdPhysicalUnitsCalibrated,
                  nativeRepresentationValid || derivedRepresentationValid,
                  (config.grmhdPhysicalUnitsV1.header.z & requiredUnitFlags) == requiredUnitFlags,
                  config.diskGrmhdVelScaleArg == 1.0,
                  config.diskGrmhdDensityScaleArg == 1.0,
                  config.diskGrmhdBScaleArg == 1.0,
                  config.diskGrmhdEmissionScaleArg == 1.0,
                  config.diskGrmhdAbsorptionScaleArg == 1.0,
                  config.grmhdTransportAlphaScaleArg == 1.0,
                  (config.diskGrmhdDebugID == 0 ||
                   config.diskGrmhdDebugID == 66 ||
                   config.diskGrmhdDebugID == 67 ||
                   config.diskGrmhdDebugID == 68 ||
                   config.diskGrmhdDebugID == 69),
                  !config.diskPolarizedRTEnabled,
                  !config.visibleModeEnabled,
                  config.photosphereRhoThresholdResolved == 0.0,
                  !config.rayBundleEnabled,
                  !config.rayBundleActive,
                  config.grmhdBranchIsolationID == 0,
                  config.grmhdSmoothWeightModeID == 0,
                  config.grmhdSmoothEmissionScaleArg == 1.0,
                  config.grmhdCloudEmissionScaleArg == 1.0,
                  !config.diskAtlasEnabled,
                  config.diskPrecisionTextureArg == 0.0,
                  !config.diskPrecisionCloudsEnabled,
                  config.diskCloudCoverageArg == 0.0,
                  config.diskCloudOpticalDepthArg == 0.0,
                  config.diskCloudPorosityArg == 0.0,
                  config.diskCloudShadowStrengthArg == 0.0,
                  config.backgroundModeID == 0,
                  config.backgroundStarDensityArg == 0.0,
                  config.backgroundStarStrengthArg == 0.0,
                  config.backgroundNebulaStrengthArg == 0.0 else {
                fail("resolved covariant GRMHD transfer no longer satisfies its strict host specialization contract")
            }
        }
        guard let device = MTLCreateSystemDefaultDevice() else {
            fail("no Metal device available (check permissions/runtime context)")
        }
        guard let queue = device.makeCommandQueue() else {
            fail("failed to create Metal command queue")
        }
        let loadedLibrary = try loadMetalLibrary(
            device: device,
            config: config,
            packedParams: params
        )
        if config.ksPrimaryCandidateEnabled {
            guard compiledMetalMathMode == "safe-precise",
                  loadedLibrary.loadPolicy ==
                    RendererProductPairContract.metalLibraryLoadPolicy,
                  loadedLibrary.productPairPolicy ==
                    RendererProductPairContract.productPairPolicy,
                  !loadedLibrary.productPairManifestSHA256.isEmpty,
                  loadedLibrary.rendererSourceFileCount > 0,
                  !loadedLibrary.rendererSourceAggregateSHA256.isEmpty else {
                fail(
                    "cartesian-ks-candidate requires the attested safe-precise " +
                    "executable-adjacent renderer product pair"
                )
            }
        }
        if config.diskVolumeFormatArg == 2 {
            guard compiledMetalMathMode == "safe-precise",
                  loadedLibrary.loadPolicy ==
                    RendererProductPairContract.metalLibraryLoadPolicy,
                  loadedLibrary.productPairPolicy ==
                    RendererProductPairContract.productPairPolicy,
                  loadedLibrary.rendererSourceFileCount > 0,
                  loadedLibrary.rendererSourceFileCount ==
                    config.grmhdNativeRendererSourceFileCount,
                  !config.grmhdNativeRendererSourceAggregateSHA256.isEmpty,
                  loadedLibrary.rendererSourceAggregateSHA256 ==
                    config.grmhdNativeRendererSourceAggregateSHA256 else {
                fail(
                    "runtime-native format 2 requires the attested safe-precise " +
                    "executable-adjacent renderer product pair; explicit/bundled " +
                    "or source-aggregate-mismatched metallibs are forbidden"
                )
            }
        }
        let library = loadedLibrary.library
        print(
            "metal library policy=\(loadedLibrary.loadPolicy), " +
            "sha256=\(loadedLibrary.sha256), path=\(loadedLibrary.path)"
        )
        // docs/realism/29: the fast-math field build carries a marker kernel.
        let eddyFastMath = library.functionNames.contains("mriEddyFastMathMarkerV1")
        print("[swift] mri-eddy field math: \(eddyFastMath ? "fast" : "exact")")
        let grmhdUnitsReadbackPipeline: MTLComputePipelineState?
        if config.grmhdUnitsReadbackPath.isEmpty {
            grmhdUnitsReadbackPipeline = nil
        } else {
            guard let function = library.makeFunction(name: "readGRMHDPhysicalUnitsV1") else {
                fail("failed to load readGRMHDPhysicalUnitsV1 Metal diagnostic kernel")
            }
            grmhdUnitsReadbackPipeline = try device.makeComputePipelineState(function: function)
        }
        let observerWorldlineReadbackPipeline: MTLComputePipelineState?
        if config.observerWorldlineReadbackPath.isEmpty {
            observerWorldlineReadbackPipeline = nil
        } else {
            guard config.observerWorldlineEnabled else {
                fail("--observer-worldline-readback requires an enabled observer worldline")
            }
            guard let function = library.makeFunction(name: "readObserverWorldlineV1") else {
                fail("failed to load readObserverWorldlineV1 Metal diagnostic kernel")
            }
            observerWorldlineReadbackPipeline = try device.makeComputePipelineState(function: function)
        }
        let ksObserverWorldlineReadbackPipeline: MTLComputePipelineState?
        if config.ksObserverWorldlineReadbackPath.isEmpty {
            ksObserverWorldlineReadbackPipeline = nil
        } else {
            guard config.ksObserverWorldlineDiagnosticEnabled else {
                fail(
                    "--ks-observer-worldline-readback requires the fixed " +
                    "diagnostic schedule"
                )
            }
            guard let function = library.makeFunction(
                name: "readObserverWorldlineKSV2"
            ) else {
                fail(
                    "failed to load readObserverWorldlineKSV2 from the " +
                    "selected default.metallib"
                )
            }
            ksObserverWorldlineReadbackPipeline =
                try device.makeComputePipelineState(function: function)
        }

        let mriEddyModeTable = try MriEddyModeTableV1.make(
            device: device, library: loadedLibrary.library, params: params
        )
        let boxLightTex = try config.boxLight?.makeTexture(device: device, config: config, params: params)
        let diskAtlasTex = boxLightTex ?? mriEddyModeTable?.texture ?? makeFloat4Texture2D(
            device: device,
            width: Int(max(params.diskAtlasWidth, 1)),
            height: Int(max(params.diskAtlasHeight, 1)),
            data: config.diskAtlasData,
            label: "diskAtlas",
            // Mosaic atlases are footprint-filtered (atlas mode 3); every other
            // atlas keeps a single base level.
            mipmappedWrapX: params.diskAtlasMode == 3
        )
        let diskVol0Tex = makeFloat4Texture3D(
            device: device,
            width: Int(max(params.diskVolumeR0, 1)),
            height: Int(max(params.diskVolumePhi0, 1)),
            depth: Int(max(params.diskVolumeZ0, 1)),
            data: config.diskVolume0Data,
            label: "diskVol0"
        )
        let diskVol1Tex = makeFloat4Texture3D(
            device: device,
            width: Int(max(params.diskVolumeR1, 1)),
            height: Int(max(params.diskVolumePhi1, 1)),
            depth: Int(max(params.diskVolumeZ1, 1)),
            data: config.diskVolume1Data,
            label: "diskVol1"
        )

        let resourcePolicy = RenderResourcePolicy(config: config, params: params, device: device)
        let setupFlags = RenderExecutionPlanning.makeFlags(config: config, policy: resourcePolicy)
        let mriAtlasTransportCache = mriAtlasTransportCacheContract(
            config, params, setupFlags, resourcePolicy
        )
        // Full-frame in-memory records are 64 B per pixel. Without the retired
        // lite record there is no smaller in-memory format, so an oversized
        // frame stops here with the route that does fit, instead of switching
        // record format silently.
        if setupFlags.effectiveUseInMemoryCollisions &&
            resourcePolicy.workingSetCap > 0 &&
            resourcePolicy.projectedFullComposeBytes > Int(Double(resourcePolicy.workingSetCap) * 0.92) {
            let gib = { (b: Int) in String(format: "%.1f GiB", Double(b) / 1_073_741_824.0) }
            fail("full-frame collision records need \(gib(resourcePolicy.projectedFullComposeBytes)), over 92% of the \(gib(resourcePolicy.workingSetCap)) GPU working set; use --linear32-intermediate (tiled trace + HDR file, same record) or a smaller frame")
        }
        if config.observerWorldlineEnabled && !setupFlags.effectiveUseDirectLinear {
            fail("observer worldline shutter requires the validated direct-linear HDR path; \(resourcePolicy.directLinearUnsafeReason)")
        }
        let compileCollisionCompose = !(setupFlags.effectiveUseDirectLinear || setupFlags.effectiveUseLinear32Intermediate)
        // Same rule as RenderExecutionPlan.activeTracePipeline (which checks
        // the result), so only the trace kernel this render dispatches compiles.
        let activeTraceKind: TraceKernelKind = {
            setupFlags.effectiveUseDirectLinear ? .linear : .full
        }()
        let fullFrameComposeFits =
            resourcePolicy.workingSetCap <= 0 ||
            resourcePolicy.projectedFullComposeBytes <= Int(Double(resourcePolicy.workingSetCap) * 0.92)
        let compileCollisionFinalCompose =
            compileCollisionCompose &&
            (!config.autoExposureEnabled ||
             resourcePolicy.composeStrategyPreference == .tileFirst ||
             !fullFrameComposeFits)
        let compileBHLinearTileCompose =
            config.composeGPU &&
            config.gpuFullCompose &&
            config.autoExposureEnabled &&
            !setupFlags.effectiveUseDirectLinear &&
            (resourcePolicy.composeStrategyPreference == .tileFirst || !fullFrameComposeFits)
        // The scientific/linear audit presentation has already rejected every
        // non-neutral display and camera effect.  Select small, ABI-matched
        // collision/full-HDR/tiled-HDR final kernels for this exact contract;
        // all three stay available so an allocation fallback cannot substitute
        // a pipeline with different buffer or addressing semantics.
        // Terminal status/convergence maps are already produced as raw linear
        // RGB by comp_collision_tile_rgb.  They need none of the generic
        // camera/cinematic compose graph, whose cold function-constant
        // specialization can take minutes (or wedge the driver compiler) for
        // an otherwise tiny diagnostic render.  Admit these two audit-only
        // modes to the same small, ABI-identical scientific display kernels.
        let terminalAuditSourceMode =
            config.composeAnalysisMode == 73 ||
            config.composeAnalysisMode == 74
        let rtCovariantExclusionAuditSourceMode =
            config.composeAnalysisMode == 76 ||
            config.composeAnalysisMode == 77
        // --grmhd-units-readback is a one-value GPU ABI/provenance probe.  It
        // exits before trace/compose (see Renderer.render), so compiling the
        // generic cinematic compose graph here is both unused and a cold-start
        // reliability hazard.  The small scientific kernels preserve the
        // runtime ABI while the dedicated readback kernel does the only work.
        let diagnosticReadbackOnly =
            !config.grmhdUnitsReadbackPath.isEmpty ||
            !config.ksObserverWorldlineReadbackPath.isEmpty
        let scientificLinearSourceMode =
            config.composeAnalysisMode == 0 ||
            terminalAuditSourceMode ||
            rtCovariantExclusionAuditSourceMode ||
            (config.diskPhysicsModeID == 2 && config.composeAnalysisMode == 1)
        let scientificLinearCompose = diagnosticReadbackOnly || (
            config.presentationModeID == 1 &&
            config.composeLookID == 4 &&
            scientificLinearSourceMode &&
            config.composeCameraModelID == 0 &&
            config.cameraProfileID == 0 &&
            config.composeCameraPsfSigmaArg <= 1.0e-6 &&
            config.composeCameraReadNoiseArg <= 1.0e-6 &&
            config.composeCameraShotNoiseArg <= 1.0e-6 &&
            config.composeCameraFlareStrengthArg <= 1.0e-6 &&
            config.composeDitherArg.magnitude <= 1.0e-6 &&
            config.backgroundModeID == 0
        )
        // Profile-7 activity is a normalized source diagnostic, not scene
        // radiance.  The generic collision compose graph can take minutes to
        // cold-specialize and would also apply dither/sensor effects after the
        // source-level clamp.  Admit the small direct-display kernel only for
        // this exact data-only route and collision ABI.
        let normalizedCollisionDiagnosticCompose =
            compileCollisionCompose &&
            config.realismProfileID == 7 &&
            config.composeAnalysisMode == 42 &&
            config.diskPhysicsModeID == 0 &&
            config.visibleTeffModelID == 3 &&
            config.diskModelResolved == "atlas" &&
            config.diskAtlasEnabled &&
            params.diskAtlasMode == 2 &&
            config.backgroundModeID == 0
        let mriPreviewEyeCompose = mriPreviewEyeComposeContract(config)
        if ProcessInfo.processInfo.environment["BH_TRACE_PIPELINES"] == "1" {
            FileHandle.standardError.write(Data(
                "pipeline-policy scientificLinear=\(scientificLinearCompose) mriPreviewEye=\(mriPreviewEyeCompose) normalizedCollisionDiagnostic=\(normalizedCollisionDiagnosticCompose) presentation=\(config.presentationModeID) look=\(config.composeLookID) analysis=\(config.composeAnalysisMode) camera=\(config.composeCameraModelID)/\(config.cameraProfileID) psf=\(config.composeCameraPsfSigmaArg) noise=\(config.composeCameraReadNoiseArg)/\(config.composeCameraShotNoiseArg) flare=\(config.composeCameraFlareStrengthArg) dither=\(config.composeDitherArg) background=\(config.backgroundModeID)\n".utf8
            ))
            if config.realismProfileID == 7 && !mriPreviewEyeCompose {
                FileHandle.standardError.write(Data(
                    "mri-preview-eye-contract compose=\(config.composeGPU)/\(config.gpuFullCompose) direct=\(setupFlags.effectiveUseDirectLinear) autoExposure=\(config.autoExposureEnabled)/\(config.exposureModeID) source=\(config.diskPhysicsModeID)/\(config.visibleModeEnabled)/\(config.visibleTeffModelID)/\(config.diskModelResolved)/\(config.diskAtlasEnabled)/\(config.diskNoiseModel)/\(config.realismProfileID) eye=\(config.cameraModelID)/\(config.composeCameraModelID)/\(config.cameraProfileID)/\(config.eyePhotometricEnabled) cameraFlags=\(config.cameraFlags) color=\(config.cameraColorParams) sensor=\(config.cameraSensorParams) noiseParams=\(config.cameraNoiseParams) photon=\(config.cameraPhotonNoiseEnabled)/\(config.cameraPhotonParams) diffraction=\(config.cameraDiffractionParams) glare=\(config.cameraGlareParams) eyeArgs=\(config.eyeNDArg)/\(config.eyeAdaptationArg)/\(config.eyeTargetLuminanceArg)/\(config.eyeWhiteMultipleArg) texture=\(config.diskPrecisionCloudsEnabled)/\(config.diskPrecisionTextureArg)/\(config.diskCloudCoverageArg)/\(config.diskCloudOpticalDepthArg)/\(config.diskTurbulenceArg)\n".utf8
                ))
            }
        }
        let traceKernelBase: String
        if config.ksPrimaryCandidateEnabled {
            traceKernelBase = "renderBHKSCartesianPrimaryCandidate"
        } else {
            // Adaptive SSAA first: in a volume sweep it carries the path cache
            // itself (docs/realism/30).
            traceKernelBase = config.adaptiveSSAATau > 0
                ? "renderBHClassicAdaptive"
                : (config.volumePathCacheSweep
                    ? "renderBHClassicPathCache"
                    : (config.rayBundleActive ? "renderBHBundle" : "renderBHClassic"))
        }
        // Global kernels write at full-frame indices into the frame collision
        // buffer; local kernels write at tile indices into the per-slot tile
        // buffer.  The trace encoder binds by the *effective* flag (tile-first
        // compose drops the in-memory buffer), so the kernel must follow the
        // same flag or a tiled render stores past its tile buffer.
        let traceKernelName = setupFlags.effectiveUseInMemoryCollisions
            ? "\(traceKernelBase)Global" : traceKernelBase
        let linearTraceKernelName = observerWorldlineTraceKernelName(config)
        // Legacy Kerr chi=0 is intentionally evolved in the regular
        // Schwarzschild chart. The opt-in Cartesian-KS candidate is the one
        // exception: metricSpecialization keeps its a=0 case in the same Kerr
        // chart and signed-spin validation corpus.
        let metricFC = metricSpecialization(config)
        let physicsModeFC = config.diskPhysicsModeID
        let visibleModeFC = visibleModeSpecialization(config)
        let traceDebugOffFC = traceDebugOffSpecialization(config)
        let grmhdWeightModeFC = config.grmhdSmoothWeightModeID
        let visibleEmissionModeFC = config.visibleEmissionModelID
        let covariantGRMHDRTFC = covariantGRMHDRTSpecialization(config)
        let kerrChartFC = kerrChartSpecialization(config)
        let pipelines = try MetalPipelines.makeRenderPipelines(
            device: device,
            library: library,
            traceKernelName: traceKernelName,
            traceLinearKernelName: linearTraceKernelName,
            composeLinearTileKernelName: "composeLinearRGBTile",
            metric: metricFC,
            physicsMode: physicsModeFC,
            visibleMode: visibleModeFC,
            traceDebugOff: traceDebugOffFC,
            grmhdWeightMode: grmhdWeightModeFC,
            visibleEmissionMode: visibleEmissionModeFC,
            covariantGRMHDRT: covariantGRMHDRTFC,
            kerrChart: kerrChartFC,
            pixelFilter: pixelFilterSpecialization(config),
            boxLight: boxLightSpecialization(config),
            scientificLinearCompose: scientificLinearCompose,
            mriPreviewEyeCompose: mriPreviewEyeCompose,
            normalizedCollisionDiagnosticCompose:
                normalizedCollisionDiagnosticCompose,
            onlyTrace: activeTraceKind,
            compileCollisionCompose: compileCollisionCompose,
            compileCollisionFinalCompose: compileCollisionFinalCompose || scientificLinearCompose,
            compileBHLinearTileCompose: compileBHLinearTileCompose || scientificLinearCompose || mriPreviewEyeCompose,
            compileMRIAtlasSourceRefresh: mriAtlasTransportCache,
            compileCameraExpose: config.physicalCameraEnabled,
            archiveLibrarySHA256: loadedLibrary.sha256
        )

        return RenderRuntime(
            device: device,
            queue: queue,
            metalLibraryPath: loadedLibrary.path,
            metalLibrarySHA256: loadedLibrary.sha256,
            metalLibraryLoadPolicy: loadedLibrary.loadPolicy,
            productPairPolicy: loadedLibrary.productPairPolicy,
            productPairManifestSHA256: loadedLibrary.productPairManifestSHA256,
            rendererSourceFileCount: loadedLibrary.rendererSourceFileCount,
            rendererSourceAggregateSHA256:
                loadedLibrary.rendererSourceAggregateSHA256,
            metalFunctionConstantMetric: metricFC,
            metalFunctionConstantPhysicsMode: physicsModeFC,
            metalFunctionConstantVisibleMode: visibleModeFC,
            metalFunctionConstantTraceDebugOff: traceDebugOffFC,
            metalFunctionConstantGRMHDWeightMode: grmhdWeightModeFC,
            metalFunctionConstantVisibleEmissionMode: visibleEmissionModeFC,
            metalFunctionConstantCovariantGRMHDRT: covariantGRMHDRTFC,
            metalFunctionConstantKerrChart: kerrChartFC,
            metalFunctionConstantPixelFilter: pixelFilterSpecialization(config),
            metalFunctionConstantBoxLight: boxLightSpecialization(config),
            mriPreviewEyeCompose: mriPreviewEyeCompose,
            collisionTraceKernelName: traceKernelName,
            linearTraceKernelName: linearTraceKernelName,
            rayBundleActive: config.rayBundleActive,
            diskVolumeFormat: config.diskVolumeFormatArg,
            diskVolumeDimensions: SIMD3<UInt32>(
                UInt32(config.diskVolumeR), UInt32(config.diskVolumePhi),
                UInt32(config.diskVolumeZ)
            ),
            diskVolume0SHA256: sha256Hex(config.diskVolume0Data),
            diskVolume1SHA256: sha256Hex(config.diskVolume1Data),
            grmhdMetadataSHA256: config.grmhdPhysicalUnitsMetadataSHA256,
            grmhdPhysicalUnitsPayloadSHA256: abiSHA256(config.grmhdPhysicalUnitsV1),
            grmhdNativeGridPayloadSHA256: abiSHA256(config.grmhdNativeGridV1),
            diskAtlasTex: diskAtlasTex,
            mriEddyModeTable: mriEddyModeTable,
            diskVol0Tex: diskVol0Tex,
            diskVol1Tex: diskVol1Tex,
            tracePipeline: pipelines.tracePipeline,
            traceLinearPipeline: pipelines.traceLinearPipeline,
            composePipeline: pipelines.composePipeline,
            composeLinearPipeline: pipelines.composeLinearPipeline,
            composeLinearTilePipeline: pipelines.composeLinearTilePipeline,
            composeBHLinearPipeline: pipelines.composeBHLinearPipeline,
            composeBHLinearTilePipeline: pipelines.composeBHLinearTilePipeline,
            cloudHistPipeline: pipelines.cloudHistPipeline,
            cloudHistLinearPipeline: pipelines.cloudHistLinearPipeline,
            lumHistPipeline: pipelines.lumHistPipeline,
            lumHistLinearPipeline: pipelines.lumHistLinearPipeline,
            lumHistLinearTileCloudPipeline: pipelines.lumHistLinearTileCloudPipeline,
            solveCloudStatsPipeline: pipelines.solveCloudStatsPipeline,
            solveExposurePipeline: pipelines.solveExposurePipeline,
            composePyrBuild0Pipeline: pipelines.composePyrBuild0Pipeline,
            composePyrDownPipeline: pipelines.composePyrDownPipeline,
            composePyrUpAddPipeline: pipelines.composePyrUpAddPipeline,
            composeDiffractionFarPipeline: pipelines.composeDiffractionFarPipeline,
            composeCameraExposePipeline: pipelines.composeCameraExposePipeline,
            mriAtlasSourceRefreshPipeline: pipelines.mriAtlasSourceRefreshPipeline,
            compiledTraceKind: pipelines.compiledTraceKind,
            grmhdUnitsReadbackPipeline: grmhdUnitsReadbackPipeline,
            observerWorldlineReadbackPipeline: observerWorldlineReadbackPipeline,
            ksObserverWorldlineReadbackPipeline:
                ksObserverWorldlineReadbackPipeline
        )
    }

    /// Opt-in synchronous schedule readback for the production validator only.
    /// Normal renders do not compile this pipeline and incur no synchronization.
    static func writeObserverWorldlineReadback(
        config: ResolvedRenderConfig,
        runtime: RenderRuntime
    ) throws {
        guard !config.observerWorldlineReadbackPath.isEmpty else { return }
        guard config.observerWorldlineEnabled,
              !config.observerWorldlineSamplesV1.isEmpty,
              let pipeline = runtime.observerWorldlineReadbackPipeline else {
            fail("observer worldline readback requires a populated schedule and diagnostic pipeline")
        }
        guard Int(config.observerWorldlineHeaderV1.layout.x) ==
                config.observerWorldlineSamplesV1.count,
              config.observerWorldlineAccelerationsBL.count ==
                config.observerWorldlineSamplesV1.count else {
            fail("observer worldline readback header/sample count mismatch")
        }
        let sampleBytes = config.observerWorldlineSamplesV1.count
            * MemoryLayout<ObserverWorldlineSampleV1>.stride
        let samples = config.observerWorldlineSamplesV1
        let sampleBuffer = samples.withUnsafeBytes { raw -> MTLBuffer? in
            guard let base = raw.baseAddress else { return nil }
            return runtime.device.makeBuffer(
                bytes: base, length: sampleBytes, options: .storageModeShared
            )
        }
        guard let sampleBuffer, let output = runtime.device.makeBuffer(
            length: MemoryLayout<ObserverWorldlineReadbackV1>.stride,
            options: .storageModeShared
        ), let digestOutput = runtime.device.makeBuffer(
            length: samples.count * MemoryLayout<SIMD4<UInt32>>.stride,
            options: .storageModeShared
        ) else {
            fail("failed to allocate observer worldline readback buffers")
        }
        memset(output.contents(), 0, output.length)
        memset(digestOutput.contents(), 0, digestOutput.length)
        guard let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            fail("failed to create observer worldline readback command")
        }
        var header = config.observerWorldlineHeaderV1
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(&header, length: MemoryLayout<ObserverWorldlineHeaderV1>.stride, index: 0)
        encoder.setBuffer(sampleBuffer, offset: 0, index: 1)
        encoder.setBuffer(output, offset: 0, index: 2)
        encoder.setBuffer(digestOutput, offset: 0, index: 3)
        encoder.dispatchThreads(
            MTLSize(width: samples.count, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(
                width: min(max(pipeline.threadExecutionWidth, 1), pipeline.maxTotalThreadsPerThreadgroup),
                height: 1,
                depth: 1
            )
        )
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        if command.status != .completed {
            throw command.error ?? NSError(
                domain: "Blackhole", code: 122,
                userInfo: [NSLocalizedDescriptionKey: "observer worldline readback Metal command failed"]
            )
        }
        let value = output.contents().load(as: ObserverWorldlineReadbackV1.self)
        let flags = value.header.z
        let fastLight =
            (flags & ObserverWorldlineFlags.fastLight) != 0
        let slowLight =
            (flags & ObserverWorldlineFlags.slowLight) != 0
        let periodicFixture =
            (flags & ObserverWorldlineFlags.periodicTimeFixture) != 0
        let slowLightReadback =
            (flags & ObserverWorldlineFlags.slowLightReadback) != 0
        guard fastLight != slowLight,
              (!periodicFixture || slowLight),
              (!slowLightReadback || slowLight),
              config.observerSourceTiming ==
                (slowLight ? "slow-light" : "fast-light"),
              config.observerSlowLightPeriodicFixtureEnabled ==
                periodicFixture,
              (!config.observerSlowLightReadbackPath.isEmpty) ==
                slowLightReadback else {
            fail("observer worldline source-timing flags differ from the host timing contract")
        }
        guard let first = samples.first, let last = samples.last else {
            fail("observer worldline readback lost its sample array")
        }
        guard value.header == header.header,
              value.layout == header.layout,
              value.properTime == header.properTime,
              value.diagnostics == header.diagnostics,
              value.firstEvent == first.observer.eventBL,
              value.firstVelocity == first.observer.uBL,
              value.firstRight == first.observer.eRightBL,
              value.firstUp == first.observer.eUpBL,
              value.firstBack == first.observer.eBackBL,
              value.firstTiming == first.timing,
              value.lastEvent == last.observer.eventBL,
              value.lastVelocity == last.observer.uBL,
              value.lastRight == last.observer.eRightBL,
              value.lastUp == last.observer.eUpBL,
              value.lastBack == last.observer.eBackBL,
              value.lastTiming == last.timing else {
            fail("observer worldline Metal readback differs from the bound buffer-6/7 schedule")
        }
        func sampleDigest(_ input: ObserverWorldlineSampleV1) -> SIMD4<UInt32> {
            var sample = input
            return withUnsafeBytes(of: &sample) { raw in
                precondition(raw.count == MemoryLayout<ObserverWorldlineSampleV1>.stride)
                let words = raw.baseAddress!.assumingMemoryBound(to: UInt32.self)
                var digest = SIMD4<UInt32>(2166136261, 2246822519, 3266489917, 668265263)
                for block in 0..<10 {
                    let salt = UInt32(0x9e3779b9) &* UInt32(block + 1)
                    var advanced = SIMD4<UInt32>.zero
                    for lane in 0..<4 {
                        advanced[lane] = (digest[lane] ^ (words[4 * block + lane] ^ salt))
                            &* UInt32(16_777_619)
                    }
                    digest = SIMD4<UInt32>(
                        advanced.x ^ advanced.y,
                        advanced.y ^ advanced.z,
                        advanced.z ^ advanced.w,
                        advanced.w ^ advanced.x
                    )
                }
                return digest
            }
        }
        let metalDigests = digestOutput.contents().bindMemory(
            to: SIMD4<UInt32>.self,
            capacity: samples.count
        )
        var combinedDigest = SIMD4<UInt32>.zero
        for index in samples.indices {
            let expected = sampleDigest(samples[index])
            guard metalDigests[index] == expected else {
                fail("observer worldline Metal digest differs at schedule event \(index)")
            }
            for lane in 0..<4 { combinedDigest[lane] ^= expected[lane] }
        }
        var scheduleHasher = SHA256()
        samples.withUnsafeBytes { scheduleHasher.update(bufferPointer: $0) }
        let scheduleSHA256 = scheduleHasher.finalize().map { String(format: "%02x", $0) }.joined()
        func array(_ v: SIMD4<Float>) -> [Double] {
            [v.x, v.y, v.z, v.w].map(Double.init)
        }
        func array(_ v: SIMD4<Double>) -> [Double] {
            [v.x, v.y, v.z, v.w]
        }
        let eventReports: [[String: Any]] = samples.indices.map { index in
            let sample = samples[index]
            return [
                "eventBL": array(sample.observer.eventBL),
                "velocityBL": array(sample.observer.uBL),
                "accelerationBL": array(config.observerWorldlineAccelerationsBL[index]),
                "rightBL": array(sample.observer.eRightBL),
                "upBL": array(sample.observer.eUpBL),
                "backBL": array(sample.observer.eBackBL),
                "timing": array(sample.timing),
                "indices": [sample.indices.x, sample.indices.y,
                            sample.indices.z, sample.indices.w],
            ]
        }
        guard let apparentRotation = config.observerApparentRotationV1 else {
            fail("observer worldline readback is missing host apparent-rotation diagnostics")
        }
        guard config.observerApparentRotationEventsV1.count == samples.count else {
            fail("observer worldline readback apparent-rotation event count mismatch")
        }
        let apparentRotationData = try JSONEncoder().encode(apparentRotation)
        let apparentRotationObject = try JSONSerialization.jsonObject(
            with: apparentRotationData, options: []
        )
        let apparentRotationEventsData = try JSONEncoder().encode(
            config.observerApparentRotationEventsV1
        )
        let apparentRotationEventsObject = try JSONSerialization.jsonObject(
            with: apparentRotationEventsData, options: []
        )
        let report: [String: Any] = [
            "schema": "observerWorldlineMetalReadbackV1",
            "status": "PASS",
            "rendererProductPair": [
                "policy": runtime.productPairPolicy,
                "manifestSHA256": runtime.productPairManifestSHA256,
                "metalLibraryLoadPolicy": runtime.metalLibraryLoadPolicy,
                "metalLibrarySHA256": runtime.metalLibrarySHA256,
            ],
            "traceBinding": "ObserverWorldlineHeaderV1/64-byte/buffer6 + ObserverWorldlineSampleV1/160-byte/buffer7",
            "header": [value.header.x, value.header.y, value.header.z, value.header.w],
            "layout": [value.layout.x, value.layout.y, value.layout.z, value.layout.w],
            "properTimeM": array(value.properTime),
            "diagnostics": array(value.diagnostics),
            "firstEventBL": array(value.firstEvent),
            "firstVelocityBL": array(value.firstVelocity),
            "firstRightBL": array(value.firstRight),
            "firstUpBL": array(value.firstUp),
            "firstBackBL": array(value.firstBack),
            "firstTiming": array(value.firstTiming),
            "lastEventBL": array(value.lastEvent),
            "lastVelocityBL": array(value.lastVelocity),
            "lastRightBL": array(value.lastRight),
            "lastUpBL": array(value.lastUp),
            "lastBackBL": array(value.lastBack),
            "lastTiming": array(value.lastTiming),
            "events": eventReports,
            "apparentRotation": apparentRotationObject,
            "apparentRotationEvents": apparentRotationEventsObject,
            "allEventDigestsCompared": samples.count,
            "combinedEventDigest": [combinedDigest.x, combinedDigest.y, combinedDigest.z, combinedDigest.w],
            "scheduleSHA256": scheduleSHA256,
            "transportProductionSteps": config.observerWorldlineTransportSteps,
            "transportValidationSteps": config.observerWorldlineTransportValidationSteps,
            "transportStepHalvingMaxLocalTetradError": config.observerWorldlineTransportRefinementMax,
            "serializedJSONHardLimitBytes": 32 * 1024 * 1024,
            "diagnosticReadbackEventCap": 8_192,
            "primaryRayRetraceKernel": observerWorldlineTraceKernelName(config),
            "sourceTiming": slowLight ? "slow-light" : "fast-light",
            "sourceFrozenAcrossShutter": !periodicFixture,
            "slowLightClaimAllowed": slowLight,
            "slowLightEmissionTimeEncoding": slowLight
                ? "t_emit/M=eventBL.t+CollisionInfo.ct/(0.5*Params.rs); signed backward-q=-k offset; abs forbidden"
                : "not-active",
            "slowLightPeriodicFixtureEnabled": periodicFixture,
            "slowLightPeriodicFixturePeriodM": periodicFixture ? 32.0 : 0.0,
            "slowLightPeriodicFixtureEpsilon": periodicFixture ? 0.08 : 0.0,
            "slowLightPeriodicFixtureEquation": periodicFixture
                ? "A(t)=1-epsilon/2*(1-cos(2*pi*(t-t0)/period)); epsilon=0.08, period=32M, t0=0; spatially uniform and non-heating"
                : "not-active",
            "observerDynamicSourceSlowLightExercised":
                slowLight && periodicFixture,
            "slowLightCoordinateTimeUnit": slowLight ? "M" : "not-active",
            "slowLightTGSeconds": slowLight
                ? Double(config.observerStateV1.scales.w) : 0.0,
            "slowLightReadbackPath": config.observerSlowLightReadbackPath,
            "slowLightReadbackSchema":
                config.observerSlowLightReadbackPath.isEmpty
                    ? "none" : "observerSlowLightRayReadbackV1",
            "slowLightReadbackStrideBytes":
                config.observerSlowLightReadbackPath.isEmpty ? 0 : 48,
            "slowLightScientificPromotionAllowed": false,
        ]
        let data = try JSONSerialization.data(
            withJSONObject: report,
            options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        )
        let serializedJSONHardLimitBytes = 32 * 1024 * 1024
        guard data.count <= serializedJSONHardLimitBytes else {
            fail("observer worldline readback serialized JSON exceeds the 32 MiB hard limit (actual=\(data.count) bytes, events=\(samples.count)); reduce the acquisition event count")
        }
        let url = URL(fileURLWithPath: config.observerWorldlineReadbackPath)
        try FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(), withIntermediateDirectories: true
        )
        try data.write(to: url, options: .atomic)
    }

    /// Opt-in synchronous readback used only by the production unit validator.
    /// Normal renders never compile this pipeline and never incur a CPU/GPU
    /// synchronization point.
    static func writeGRMHDUnitsReadback(
        config: ResolvedRenderConfig,
        runtime: RenderRuntime
    ) throws {
        guard !config.grmhdUnitsReadbackPath.isEmpty else { return }
        guard config.grmhdPhysicalUnitsCalibrated,
              let pipeline = runtime.grmhdUnitsReadbackPipeline else {
            fail("GRMHD unit readback requires a calibrated payload and diagnostic pipeline")
        }
        guard let output = runtime.device.makeBuffer(
            length: MemoryLayout<GRMHDPhysicalUnitsReadbackV1>.stride,
            options: .storageModeShared
        ) else {
            fail("failed to allocate GRMHD unit readback buffer")
        }
        memset(output.contents(), 0, output.length)
        guard let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            fail("failed to create GRMHD unit readback command")
        }
        var payload = config.grmhdPhysicalUnitsV1
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(&payload, length: MemoryLayout<GRMHDPhysicalUnitsV1>.stride, index: 0)
        encoder.setBuffer(output, offset: 0, index: 1)
        encoder.dispatchThreads(
            MTLSize(width: 1, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1)
        )
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        if command.status != .completed {
            throw command.error ?? NSError(
                domain: "Blackhole",
                code: 121,
                userInfo: [NSLocalizedDescriptionKey: "GRMHD unit readback Metal command failed"]
            )
        }
        let value = output.contents().load(as: GRMHDPhysicalUnitsReadbackV1.self)
        guard value.header == payload.header,
              value.scales0 == payload.scales0,
              value.scales1 == payload.scales1,
              value.inputs == payload.inputs,
              value.provenanceHash0 == payload.provenanceHash0,
              value.provenanceHash1 == payload.provenanceHash1 else {
            fail("GRMHD unit readback does not match the buffer-5 payload")
        }
        guard let normalizationBasis = GRMHDPhysicalUnitsNormalizationBasis.name(
            for: value.header.z
        ),
        GRMHDPhysicalUnitsNormalizationBasis.scalarContractValid(payload),
        value.consumedScales.x.isFinite, value.consumedScales.x > 0,
        value.consumedScales.y.isFinite, value.consumedScales.y > 0,
        value.consumedScales.z.isFinite, value.consumedScales.z > 0,
        value.consumedScales.w.isFinite, value.consumedScales.w > 0 else {
            fail("Metal rejected the calibrated GRMHD normalization-basis payload")
        }
        let normalizationBasisFlag = value.header.z &
            GRMHDPhysicalUnitsNormalizationBasis.mask

        let hashWords = [
            value.provenanceHash0.x, value.provenanceHash0.y,
            value.provenanceHash0.z, value.provenanceHash0.w,
            value.provenanceHash1.x, value.provenanceHash1.y,
            value.provenanceHash1.z, value.provenanceHash1.w,
        ]
        let metalHash = hashWords.map { String(format: "%08x", $0) }.joined()
        guard metalHash == config.grmhdPhysicalUnitsMetadataSHA256 else {
            fail("GRMHD unit readback provenance hash differs from the verified metadata SHA-256")
        }
        let report: [String: Any] = [
            "schema": "grmhdPhysicalUnitsMetalReadbackV1",
            "status": "PASS",
            "traceBinding": "GRMHDPhysicalUnitsV1/96-byte/buffer5",
            "readbackABI": "GRMHDPhysicalUnitsReadbackV1/112-byte",
            "flags": value.header.z,
            "calibrated": (value.header.z & GRMHDPhysicalUnitsFlags.calibrated) != 0,
            "normalizationBasis": normalizationBasis,
            "normalizationBasisFlag": normalizationBasisFlag,
            "normalizationBasisMask": GRMHDPhysicalUnitsNormalizationBasis.mask,
            "normalizationBasisABI":
                "GRMHDPhysicalUnitsV1.header.flags.bits8-10/exactly-one-v1",
            "unavailableQuantityEncoding": "exact-binary32-zero-v1",
            "exactPrimitiveVectors":
                (value.header.z & GRMHDPhysicalUnitsFlags.exactPrimitiveVectors) != 0,
            "exactPrimitiveVectorsSemantics": config.grmhdRuntimeNativePrimitiveSampling
                ? "not-applicable-native-primitives-retained"
                : "exact-closure-at-stored-output-nodes-only",
            "sampledPrimitiveFieldRepresentationExact": false,
            "runtimePrimitiveFirstOrderingProven":
                config.grmhdRuntimeNativePrimitiveSampling,
            "runtimeNumericAgreementWithinDeclaredBinary32Tolerance":
                config.grmhdRuntimeNativePrimitiveSampling,
            "runtimeMathematicalExactness": false,
            "sampledPrimitiveFieldRepresentation":
                config.grmhdRuntimeNativePrimitiveSampling
                ? "actual-metal-attested-explicit-float-trilinear-native-primitives-then-closure-within-declared-binary32-tolerance"
                : "trilinear-sampling-of-derived-output-node-beta-and-b",
            "finitePositiveThetaeField": config.grmhdFinitePositiveThetaeField,
            "thetaeRange": [config.grmhdThetaeMinimum, config.grmhdThetaeMaximum],
            "physicalUnitsV1Sidecar": [
                "role": "verified-input-scale-bridge-only",
                "renderClassification":
                    config.grmhdPhysicalUnitsSidecarRenderClassification,
                "calibrationScope": config.grmhdPhysicalUnitsSidecarCalibrationScope,
                "rendererConsumesPhysicalUnitsClaim": false,
                "rendererConsumesPhysicalUnitScaleBridgeClaim": true,
            ],
            "covariantRuntimeContract": config.grmhdCovariantTransferEnabled
                ? "runtime-gated-rt-cov-1b-candidate-v1"
                : "not-active",
            "covariantTransferRequested": config.grmhdCovariantTransferRequested,
            "covariantTransferEnabled": config.grmhdCovariantTransferEnabled,
            "covariantTransferStatus": config.grmhdCovariantTransferStatus,
            "metalFunctionConstantCovariantGRMHDRT":
                runtime.metalFunctionConstantCovariantGRMHDRT,
            "coefficientModel": config.grmhdCovariantTransferEnabled
                ? "pinned-ipole-symphony-dexter-thermal-stokes-I"
                : "not-active",
            "coefficientApplicability": config.grmhdCovariantTransferEnabled
                ? "hot-electron-domain-benchmark-only-not-full-snapshot-paper-grade"
                : "not-active",
            "coefficientDomain": config.grmhdCovariantTransferEnabled
                ? [
                    "thetae": "Theta_e>3-strict-after-local-interpolation",
                    "frequency": "nu_emit/nu_c>1-strict",
                    "nuCriticalDefinition":
                        "nu_c=(3/2)*(e*B/(2*pi*m_e*c))*sin(theta_B)*Theta_e^2",
                    "pinnedEvaluationFrequency": "nu_s=nu_c+1-Hz",
                    "outsideDomainBehavior":
                        "j_nu=alpha_nu=0-coefficient-domain-excluded-not-invalid",
                    "analyticExactZeroBoundary":
                        "ne=0-or-B=0-or-sinPitch=0-fit-not-evaluated-successful-zero-not-excluded",
                ]
                : ["status": "not-active"],
            "magnetizationPolicy": config.grmhdCovariantTransferEnabled
                ? [
                    "definition": "sigma=b_mu*b^mu/rho=|B_comoving_code|^2/rho_code",
                    "maximumInclusive": "1",
                    "semantics":
                        "local-after-interpolation-source-exclusion-before-coefficient-domain",
                ]
                : ["status": "not-active"],
            "exclusionDebugViews": config.grmhdCovariantTransferEnabled
                ? [
                    "coefficient-domain-excluded": [
                        "id": "66",
                        "noise": "excludedPathRs/totalValidSamplePathRs",
                        "emit_r_norm": "excludedSampleCount",
                        "emit_phi": "excludedPathRs",
                        "emit_z_norm": "totalValidSamplePathRs",
                    ],
                    "magnetization-excluded": [
                        "id": "67",
                        "noise": "excludedPathRs/totalValidSamplePathRs",
                        "emit_r_norm": "excludedSampleCount",
                        "emit_phi": "excludedPathRs",
                        "emit_z_norm": "totalValidSamplePathRs",
                    ],
                ]
                : ["status": ["value": "not-active"]],
            "invariantDenseDebugViews": config.grmhdCovariantTransferEnabled
                ? [
                    "invariant-dense-count": [
                        "id": "68",
                        "noise": "invariantSeparatedDenseNodeCount",
                        "emit_r_norm": "invariantSeparatedDenseNodeCount",
                        "emit_phi": "maxRelativeMomentumCorrection",
                        "emit_z_norm": "totalValidSamplePathRs",
                    ],
                    "invariant-dense-correction": [
                        "id": "69",
                        "noise": "maxRelativeMomentumCorrection",
                        "emit_r_norm": "invariantSeparatedDenseNodeCount",
                        "emit_phi": "maxRelativeMomentumCorrection",
                        "emit_z_norm": "totalValidSamplePathRs",
                    ],
                ]
                : ["status": ["value": "not-active"]],
            "fullSnapshotPaperGradeClaimAllowed": false,
            "coefficientUnits": config.grmhdCovariantTransferEnabled
                ? "Gaussian-cgs-per-frequency"
                : "not-active",
            "frequencySemantics": config.grmhdCovariantTransferEnabled
                ? "nu_emit=nu_obs*q_fluid/q_obs=nu_obs/g-v1"
                : "not-active",
            "transferPrecision": config.grmhdCovariantTransferEnabled
                ? "binary32-linear-cgs-hot-domain-coefficients-with-explicit-exclusion-ledgers-and-small-tau-series-v1"
                : "not-active",
            "observerScope": config.grmhdCovariantTransferEnabled
                ? "single-instantaneous-observer-fast-light-v1"
                : "not-active",
            "collisionTemperatureSemantics": config.grmhdCovariantTransferEnabled
                ? "observed-single-frequency-planck-brightness-temperature-cgs-v1"
                : "not-active",
            "metadataSHA256": metalHash,
            "scales": [
                "rgM": value.scales0.x,
                "tgS": value.scales0.y,
                "rho0GPerCm3": value.scales0.z,
                "b0Gauss": value.scales0.w,
                "ne0PerCm3": value.scales1.x,
                "massSolar": value.scales1.y,
                "mdotGPerS": value.scales1.z,
                "mdotEddRatio": value.scales1.w,
                "muE": value.inputs.x,
                "mdotCode": value.inputs.y,
                "eta": value.inputs.z,
                "hydrogenMassFraction": value.inputs.w,
            ],
            "metalConsumedUnitInputs": [
                "rhoCode1ToGPerCm3": value.consumedScales.x,
                "bCode1ToGaussAvailable": value.consumedScales.y,
                "neCode1ToPerCm3Available": value.consumedScales.z,
                "coordinateLength1RgToM": value.consumedScales.w,
            ],
            "absoluteFluxClaimAllowed": false,
            "incidentBoundaryCondition": config.grmhdCovariantTransferEnabled
                ? "zero-incident-radiance-v1"
                : "legacy-compose-dependent",
            "classification": config.grmhdCovariantTransferEnabled
                ? "rt-cov-1b-candidate-non-promoted"
                : "diagnostic-physical-scale-bridge",
            "remainingBlockers": config.grmhdCovariantTransferEnabled
                ? [
                    "image-level refinement and independent-code equality are not yet established",
                    "polarized covariant transfer remains outside scalar Stokes-I v1",
                    "absoluteFluxClaimAllowed remains false pending end-to-end observer-spectrum validation",
                ]
                : [
                    "legacy empirical synchrotron rhoRef/bRef/thetaRef and jNorm",
                    "legacy path lacks physical covariant emissivity/absorptivity/Faraday coefficients",
                    "legacy path is not a shared covariant photon-fluid tetrad implementation",
                ],
        ]
        let data = try JSONSerialization.data(
            withJSONObject: report,
            options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        )
        let url = URL(fileURLWithPath: config.grmhdUnitsReadbackPath)
        try FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(),
            withIntermediateDirectories: true
        )
        try data.write(to: url, options: .atomic)
    }
}
