import Foundation
import Metal

struct RenderComposeFullGPUPhaseResult {
    let composeExposure: Float
    let nextProgressMark: Int
    let lastProgressPrint: TimeInterval
}

enum RenderComposeFullGPUPhase {
    /// Binds composeBHLinear's 16-bit output (buffer 7) and its enable flag
    /// (buffer 8); nil binds a small placeholder with the flag off.
    static func bindOut16(_ enc: MTLComputeCommandEncoder, device: MTLDevice, buffer: MTLBuffer?,
                          hdr: SIMD4<Float> = .zero) {
        enc.setBuffer(buffer ?? device.makeBuffer(length: 16, options: .storageModePrivate)!, offset: 0, index: 7)
        var flag: UInt32 = buffer != nil ? 1 : 0
        enc.setBytes(&flag, length: 4, index: 8)
        var cfg = buffer != nil ? hdr : .zero
        enc.setBytes(&cfg, length: MemoryLayout<SIMD4<Float>>.stride, index: 9)
    }

    static func hdrConfig(_ config: ResolvedRenderConfig) -> SIMD4<Float> {
        guard config.hdrOutputPQ else { return .zero }
        return SIMD4<Float>(1, Float(config.hdrRefWhite), Float(config.hdrPeak), Float(config.hdrKnee))
    }

    /// Host mirror of `comp_pyr_layout` / `CompPyrStep` in
    /// Metal/Compose/helpers.metalh (blur pyramid for the lens effects).
    struct ComposePyramidStep {
        var srcW: UInt32 = 0
        var srcH: UInt32 = 0
        var dstW: UInt32 = 0
        var dstH: UInt32 = 0
        var srcOff: UInt32 = 0
        var dstOff: UInt32 = 0
        var pad0: UInt32 = 0
        var pad1: UInt32 = 0
        var a: Float = 0
        var b: Float = 0
        var pad2: Float = 0
        var pad3: Float = 0
    }

    struct ComposePyramidLayout {
        let levels: Int
        let w: [Int]
        let h: [Int]
        let off: [Int]
        let totalTexels: Int
        var inputWidth: Int = 0
        var inputHeight: Int = 0
    }

    static func composePyramidLayout(width: Int, height: Int) -> ComposePyramidLayout {
        let m = min(width, height)
        var levels = 1
        // Must match COMP_PYR_MAX_LEVELS (Compose/helpers.metalh).
        while levels < 10 && (m >> (levels + 1)) >= 5 { levels += 1 }
        var w = [Int](), h = [Int](), off = [Int]()
        var total = 0
        for k in 0..<levels {
            let f = 1 << (k + 1)
            let lw = max((width + f - 1) / f, 1)
            let lh = max((height + f - 1) / f, 1)
            w.append(lw); h.append(lh); off.append(total)
            total += lw * lh
        }
        return ComposePyramidLayout(levels: levels, w: w, h: h, off: off, totalTexels: total,
                                    inputWidth: width, inputHeight: height)
    }

    /// Builds the linear, bright-pass and accumulated-glow pyramids of the
    /// full-frame HDR intermediate. Runs after the exposure solve because the
    /// bright pass and the linear cap are defined in exposed units.
    static func encodeComposePyramid(
        runtime: RenderRuntime,
        command: MTLCommandBuffer,
        layout: ComposePyramidLayout,
        composeParams: MTLBuffer,
        linear: MTLBuffer,
        pyrLin: MTLBuffer,
        pyrBright: MTLBuffer,
        pyrGlow: MTLBuffer,
        diffractionFar: MTLBuffer? = nil
    ) {
        guard let enc = command.makeComputeCommandEncoder() else {
            fail("failed to create compose pyramid encoder")
        }
        let tgBuild = RenderThreadgroups.twoDimensional(runtime.composePyrBuild0Pipeline)
        let tgDown = RenderThreadgroups.twoDimensional(runtime.composePyrDownPipeline)
        let tgUp = RenderThreadgroups.twoDimensional(runtime.composePyrUpAddPipeline)
        enc.setComputePipelineState(runtime.composePyrBuild0Pipeline)
        enc.setBuffer(composeParams, offset: 0, index: 0)
        enc.setBuffer(linear, offset: 0, index: 1)
        enc.setBuffer(pyrLin, offset: 0, index: 2)
        enc.setBuffer(pyrBright, offset: 0, index: 3)
        enc.dispatchThreads(MTLSize(width: layout.w[0], height: layout.h[0], depth: 1), threadsPerThreadgroup: tgBuild)
        let stepLen = MemoryLayout<ComposePyramidStep>.stride
        if layout.levels > 1 {
            enc.setComputePipelineState(runtime.composePyrDownPipeline)
            for k in 1..<layout.levels {
                var step = ComposePyramidStep()
                step.srcW = UInt32(layout.w[k - 1]); step.srcH = UInt32(layout.h[k - 1])
                step.dstW = UInt32(layout.w[k]); step.dstH = UInt32(layout.h[k])
                step.srcOff = UInt32(layout.off[k - 1]); step.dstOff = UInt32(layout.off[k])
                enc.setBytes(&step, length: stepLen, index: 0)
                for buf in [pyrLin, pyrBright] {
                    enc.setBuffer(buf, offset: 0, index: 1)
                    enc.dispatchThreads(MTLSize(width: layout.w[k], height: layout.h[k], depth: 1), threadsPerThreadgroup: tgDown)
                }
            }
        }
        // Glow: acc_k = (base_k + w * S_{k+1} * up(acc_{k+1})) / S_k with
        // S_k = 1 + w * S_{k+1}; each acc level is a unit-energy kernel whose
        // octaves carry geometrically decaying energy (w = 0.85).
        let octaveWeight: Float = 0.85
        enc.setComputePipelineState(runtime.composePyrUpAddPipeline)
        enc.setBuffer(pyrBright, offset: 0, index: 1)
        enc.setBuffer(pyrGlow, offset: 0, index: 2)
        var sAbove: Float = 0
        for k in stride(from: layout.levels - 1, through: 0, by: -1) {
            var step = ComposePyramidStep()
            step.dstW = UInt32(layout.w[k]); step.dstH = UInt32(layout.h[k]); step.dstOff = UInt32(layout.off[k])
            let top = (k == layout.levels - 1)
            let src = top ? k : k + 1
            step.srcW = UInt32(layout.w[src]); step.srcH = UInt32(layout.h[src]); step.srcOff = UInt32(layout.off[src])
            let sK: Float = top ? 1 : 1 + octaveWeight * sAbove
            step.a = 1 / sK
            step.b = top ? 0 : octaveWeight * sAbove / sK
            enc.setBytes(&step, length: stepLen, index: 0)
            enc.dispatchThreads(MTLSize(width: layout.w[k], height: layout.h[k], depth: 1), threadsPerThreadgroup: tgUp)
            sAbove = sK
        }
        if let diffractionFar {
            // Aperture-diffraction tap bands on grids of 2, 4, 8 input pixels
            // (serial encoder: pyrLin above is complete).
            let pipe = runtime.composeDiffractionFarPipeline
            enc.setComputePipelineState(pipe)
            enc.setBuffer(composeParams, offset: 0, index: 0)
            enc.setBuffer(pyrLin, offset: 0, index: 1)
            enc.setBuffer(diffractionFar, offset: 0, index: 2)
            let tg = RenderThreadgroups.twoDimensional(pipe)
            for (j, g) in diffractionGrids(width: layout.inputWidth, height: layout.inputHeight).enumerated() {
                var level = UInt32(j)
                enc.setBytes(&level, length: MemoryLayout<UInt32>.stride, index: 3)
                enc.dispatchThreads(MTLSize(width: g.w, height: g.h, depth: 1), threadsPerThreadgroup: tg)
            }
        }
        enc.endEncoding()
    }

    /// Node counts of the diffraction grids (spacing 2, 4, 8 input pixels);
    /// must match comp_diff_grid_w/h and COMP_DIFF_GRIDS (Compose/helpers.metalh).
    static func diffractionGrids(width: Int, height: Int) -> [(w: Int, h: Int)] {
        [2, 4, 8].map { g in ((max(width, 1) - 1) / g + 2, (max(height, 1) - 1) / g + 2) }
    }

    static func makeDiffractionFarBuffer(device: MTLDevice, width: Int, height: Int, active: Bool) -> MTLBuffer? {
        guard active else { return nil }
        let nodes = diffractionGrids(width: width, height: height).reduce(0) { $0 + $1.w * $1.h }
        guard let b = device.makeBuffer(length: nodes * MemoryLayout<SIMD4<Float>>.stride,
                                        options: .storageModePrivate) else {
            fail("failed to allocate the far-diffraction grid")
        }
        return b
    }

    static func execute(
        _ input: RenderComposePhaseInput,
        composeExposure initialComposeExposure: Float,
        nextProgressMark initialNextProgressMark: Int,
        lastProgressPrint initialLastProgressPrint: TimeInterval
    ) throws -> RenderComposeFullGPUPhaseResult {
        let config = input.config
        let params = input.params
        let runtime = input.runtime
        let policy = input.policy
        let frameResources = input.frameResources
        let device = runtime.device
        let queue = runtime.queue

        let width = config.width
        let height = config.height
        let downsampleArg = config.downsampleArg
        let composeChunkArg = config.composeChunkArg
        let autoExposureEnabled = config.autoExposureEnabled
        let composeLookID = config.composeLookID
        let composeDitherArg = config.composeDitherArg
        let composeInnerEdgeArg = config.composeInnerEdgeArg
        let composeSpectralStepArg = config.composeSpectralStepArg
        let spectralEncodingID = config.spectralEncodingID
        let composePrecisionID = config.composePrecisionID
        let composeAnalysisMode = config.composeAnalysisMode
        let composeCameraModelID = config.composeCameraModelID
        let cameraProfileID = (composeAnalysisMode == 0) ? config.cameraProfileID : 0
        let realismProfileID = config.realismProfileID
        let composeCameraPsfSigmaArg = config.composeCameraPsfSigmaArg
        let composeCameraReadNoiseArg = config.composeCameraReadNoiseArg
        let composeCameraShotNoiseArg = config.composeCameraShotNoiseArg
        let composeCameraFlareStrengthArg = config.composeCameraFlareStrengthArg
        let backgroundModeID = config.backgroundModeID
        let backgroundStarDensityArg = config.backgroundStarDensityArg
        let backgroundStarStrengthArg = config.backgroundStarStrengthArg
        let backgroundNebulaStrengthArg = config.backgroundNebulaStrengthArg
        let preserveHighlightColor = config.preserveHighlightColor
        let diskVolumeEnabled = config.diskVolumeEnabled
        let diskPhysicsModeID = config.diskPhysicsModeID
        let lumRange = composeLuminanceLogRange(diskPhysicsModeID: diskPhysicsModeID)
        let composeLumLogMin: Float = lumRange.min
        let composeLumLogMax: Float = lumRange.max
        let outWidth = policy.outWidth
        let outHeight = policy.outHeight
        let count = policy.count
        let stride = policy.stride
        let outSize = policy.outSize
        let fullComposeOutBytes = policy.fullComposeOutBytes
        let approxTextureBytes = policy.approxTextureBytes

        let composePipeline = runtime.composePipeline
        let composeLinearPipeline = runtime.composeLinearPipeline
        let composeLinearTilePipeline = runtime.composeLinearTilePipeline
        let composeBHLinearPipeline = runtime.composeBHLinearPipeline
        let composeBHLinearTilePipeline = runtime.composeBHLinearTilePipeline
        let cloudHistPipeline = runtime.cloudHistPipeline
        let cloudHistLinearPipeline = runtime.cloudHistLinearPipeline
        let lumHistPipeline = runtime.lumHistPipeline
        let lumHistLinearPipeline = runtime.lumHistLinearPipeline
        let lumHistLinearTileCloudPipeline = runtime.lumHistLinearTileCloudPipeline
        let solveCloudStatsPipeline = runtime.solveCloudStatsPipeline
        let solveExposurePipeline = runtime.solveExposurePipeline

        let activeComposeLinearPipeline = composeLinearPipeline
        let activeComposeLinearTilePipeline = composeLinearTilePipeline
        let activeCloudHistPipeline = cloudHistPipeline

        var composeExposure = initialComposeExposure
        var nextProgressMark = initialNextProgressMark
        var lastProgressPrint = initialLastProgressPrint

        let tg = RenderThreadgroups.twoDimensional(composePipeline)
        let tgLinearTile1D = RenderThreadgroups.oneDimensional(activeComposeLinearTilePipeline)
        let composePrepassOpsTarget = autoExposureEnabled ? (2 * count) : 0

        let collisionBufferForCompose = frameResources.collisionBuffer
        if !input.directLinearEnabled && collisionBufferForCompose == nil {
            fail("gpu-full-compose requires in-memory collision buffer")
        }

        let cloudBins = 8192
        let lumBins = 4096
        let lumLogMin: Float = composeLumLogMin
        let lumLogMax: Float = composeLumLogMax
        let cloudHistBytes = cloudBins * MemoryLayout<UInt32>.stride
        let lumHistBytes = lumBins * MemoryLayout<UInt32>.stride
        let tgCloud1D = RenderThreadgroups.oneDimensional(activeCloudHistPipeline)
        let tgLinear1D = RenderThreadgroups.oneDimensional(activeComposeLinearPipeline)
        let tgLum1D = RenderThreadgroups.oneDimensional(lumHistPipeline)
        let tgLumTile1D = RenderThreadgroups.oneDimensional(lumHistLinearTileCloudPipeline)
        var globalCloudQ10: Float = 0.0
        var globalCloudQ90: Float = 1.0
        var globalCloudInvSpan: Float = 1.0 / max(globalCloudQ90 - globalCloudQ10, 1e-6)
        var exposureDebugP50: Float?
        var exposureDebugPHigh: Float?
        var exposureDebugPMid: Float?
        var exposureDebugLumSamples: UInt32?
        var exposureDebugCloudSamples: UInt32?
        var composeParamsBase = params
        let composeBaseBuf = device.makeBuffer(bytes: &composeParamsBase, length: MemoryLayout<PackedParams>.stride, options: [])!

        var composeParamsTemplate = ComposeParams(
            tileWidth: UInt32(width),
            tileHeight: UInt32(height),
            downsample: UInt32(downsampleArg),
            outTileWidth: UInt32(outWidth),
            outTileHeight: UInt32(outHeight),
            srcOffsetX: 0,
            srcOffsetY: 0,
            outOffsetX: 0,
            outOffsetY: 0,
            fullInputWidth: UInt32(width),
            fullInputHeight: UInt32(height),
            exposure: composeExposure,
            dither: composeDitherArg,
            innerEdgeMult: composeInnerEdgeArg,
            spectralStep: composeSpectralStepArg,
            cloudQ10: globalCloudQ10,
            cloudInvSpan: globalCloudInvSpan,
            look: composeLookID,
            spectralEncoding: spectralEncodingID,
            precisionMode: composePrecisionID,
            analysisMode: composeAnalysisMode,
            cloudBins: UInt32(cloudBins),
            lumBins: UInt32(lumBins),
            lumLogMin: lumLogMin,
            lumLogMax: lumLogMax,
            cameraModel: composeCameraModelID,
            cameraPsfSigmaPx: composeCameraPsfSigmaArg,
            cameraReadNoise: composeCameraReadNoiseArg,
            cameraShotNoise: composeCameraShotNoiseArg,
            cameraFlareStrength: composeCameraFlareStrengthArg,
            backgroundMode: backgroundModeID,
            backgroundStarDensity: backgroundStarDensityArg,
            backgroundStarStrength: backgroundStarStrengthArg,
            backgroundNebulaStrength: backgroundNebulaStrengthArg,
            preserveHighlightColor: preserveHighlightColor,
            diskNoiseModel: params.diskNoiseModel,
            cameraProfile: cameraProfileID,
            realismProfile: realismProfileID,
            cameraFlags: config.cameraFlags,
            cameraSceneR: config.cameraSceneR,
            cameraSceneG: config.cameraSceneG,
            cameraSceneB: config.cameraSceneB,
            cameraDisplayR: config.cameraDisplayR,
            cameraDisplayG: config.cameraDisplayG,
            cameraDisplayB: config.cameraDisplayB,
            cameraSensorParams: config.cameraSensorParams,
            cameraNoiseParams: config.cameraNoiseParams,
            cameraColorParams: config.cameraColorParams,
            cameraGlareParams: config.cameraGlareParams,
            cameraPhotonParams: config.cameraPhotonParams,
            cameraDiffractionParams: config.cameraDiffractionParams
        )
        composeParamsTemplate.diskPrecisionTexture = params.diskPrecisionTexture

        // Catalog starfield (interpreter): the sky evaluated per pixel by the
        // full-frame compose reads it through the compose parameters. Kept
        // resident on the runtime queue across sweep / serve frames.
        if !config.skyCatalogPath.isEmpty {
            let catalog = try RenderSkyCatalogV1.residentShared(path: config.skyCatalogPath, device: device, queue: queue)
            catalog.apply(to: &composeParamsTemplate, gain: config.skyCatalogGainArg)
        }

        guard let composeParamBuf = device.makeBuffer(length: MemoryLayout<ComposeParams>.stride, options: .storageModeShared) else {
            fail("failed to allocate compose param buffer")
        }
        updateBuffer(composeParamBuf, with: &composeParamsTemplate)

        let exposureSettings = composeExposureSolveSettings(
            lookID: composeLookID,
            presentationModeID: config.presentationModeID,
            realismProfileID: realismProfileID,
            diskPhysicsModeID: diskPhysicsModeID,
            diskVolumeEnabled: diskVolumeEnabled,
            exposureCompensationEV: config.autoExposureEnabled ? config.exposureEVArg : 0.0
        )
        var solveParams = ComposeSolveParams(
            cloudQuantileLow: 0.08,
            cloudQuantileHigh: 0.92,
            lumQuantile: exposureSettings.highQuantile,
            targetWhite: exposureSettings.targetWhite,
            pFloor: exposureSettings.pFloor,
            lumMidQuantile: exposureSettings.midQuantile,
            targetMid: exposureSettings.targetMid,
            maxExposureBoost: exposureSettings.maxExposureBoost
        )
        guard let solveParamBuf = device.makeBuffer(bytes: &solveParams, length: MemoryLayout<ComposeSolveParams>.stride, options: []) else {
            fail("failed to allocate compose solve param buffer")
        }
        guard let solveResultBuf = device.makeBuffer(length: MemoryLayout<ComposeSolveResult>.stride, options: .storageModeShared) else {
            fail("failed to allocate compose solve result buffer")
        }
        memset(solveResultBuf.contents(), 0, MemoryLayout<ComposeSolveResult>.stride)

        let rawComposeRows = max(1, composeChunkArg / max(width, 1))
        var composeRows = max(downsampleArg, (rawComposeRows / downsampleArg) * downsampleArg)
        if composeRows <= 0 { composeRows = downsampleArg }
        if composeRows > height { composeRows = height }
        let maxComposeOutTileCount = (width / downsampleArg) * (composeRows / downsampleArg)
        let maxComposeLinearTileCount = width * composeRows

        let fullLinearBytes = count * MemoryLayout<SIMD4<Float>>.stride
        let tiledLinearBytes = maxComposeLinearTileCount * MemoryLayout<SIMD4<Float>>.stride
        let collisionWorkingSetBytes = input.directLinearEnabled ? 0 : outSize
        let estimatedWorkingSet = collisionWorkingSetBytes + frameResources.slotBytes * frameResources.maxInFlight + approxTextureBytes + cloudHistBytes + lumHistBytes + fullComposeOutBytes
        let tileFirstCompose = (policy.composeStrategyPreference == .tileFirst) && !input.directLinearEnabled
        // Every exposure mode composes through the full-frame HDR32 linear
        // intermediate when it fits, so fixed and auto exposure share one
        // record-encoding and presentation implementation.
        let preferFullLinear = !tileFirstCompose
            && (policy.workingSetCap <= 0 || (estimatedWorkingSet + fullLinearBytes) <= Int(Double(policy.workingSetCap) * 0.92))
        let preferSingleReadback = !tileFirstCompose &&
            (policy.workingSetCap <= 0 || estimatedWorkingSet <= Int(Double(policy.workingSetCap) * 0.92))
        let fullComposeOutBuf: MTLBuffer? = preferSingleReadback
            ? device.makeBuffer(length: fullComposeOutBytes, options: .storageModeShared)
            : nil
        let composeLinearFullBuf: MTLBuffer? = input.directLinearEnabled
            ? frameResources.directLinearTraceBuf
            : (preferFullLinear ? device.makeBuffer(length: fullLinearBytes, options: .storageModePrivate) : nil)
        let preferTiledLinear = autoExposureEnabled && composeLinearFullBuf == nil
        let composeLinearTileBuf: MTLBuffer? = preferTiledLinear
            ? device.makeBuffer(length: tiledLinearBytes, options: .storageModePrivate)
            : nil
        // The fixed MRI eye pipeline intentionally has no collision-buffer ABI
        // fallback. Its host contract requires a full linear intermediate; if
        // allocation cannot satisfy that contract, stop instead of binding the
        // specialized linear kernel as a plausible-looking collision compose.
        if runtime.mriPreviewEyeCompose && composeLinearFullBuf == nil {
            fail("dedicated MRI PreviewRelease eye compose requires the full linear HDR intermediate; restart with the generic compose contract")
        }
        if tileFirstCompose {
            print("info: gpu-full-compose using tiled compose path because this render mode prefers tile-based HDR compose")
        } else if !preferSingleReadback {
            print("info: gpu-full-compose using tiled compose fallback to stay within GPU working-set budget")
        } else if fullComposeOutBuf == nil {
            print("info: gpu-full-compose falling back to tiled compose because full-frame output buffer allocation failed (\(fullComposeOutBytes) bytes)")
        }
        if autoExposureEnabled && preferFullLinear && composeLinearFullBuf == nil {
            print("info: gpu-full-compose full-frame HDR intermediate allocation failed (\(fullLinearBytes) bytes); trying tiled GPU HDR intermediate")
        }
        if preferTiledLinear && composeLinearTileBuf == nil {
            print("info: gpu-full-compose falling back to direct luminance histogram because tiled HDR intermediate allocation failed (\(tiledLinearBytes) bytes)")
        }

        let composePathSummary: String = {
            let readback = (fullComposeOutBuf != nil) ? "single-readback" : "tiled-readback"
            let source: String
            if input.directLinearEnabled {
                source = "source=hdr32-direct"
            } else if composeLinearFullBuf != nil {
                source = "source=collision->hdr32 full-frame"
            } else if composeLinearTileBuf != nil {
                source = "source=collision->hdr32 tiled"
            } else {
                source = "source=collision direct-luma"
            }
            return "gpu-full-compose \(readback), \(source)"
        }()
        print("compose path=\(composePathSummary)")

        if autoExposureEnabled {
            guard let cloudHistBuf = device.makeBuffer(length: cloudHistBytes, options: .storageModeShared) else {
                fail("failed to allocate cloud histogram buffer")
            }
            guard let lumHistBuf = device.makeBuffer(length: lumHistBytes, options: .storageModeShared) else {
                fail("failed to allocate luminance histogram buffer")
            }

            memset(cloudHistBuf.contents(), 0, cloudHistBytes)
            let cloudCmd = queue.makeCommandBuffer()!
            let cloudEnc = cloudCmd.makeComputeCommandEncoder()!
            if input.directLinearEnabled {
                guard let composeLinearFullBuf else {
                    fail("direct linear gpu-full-compose missing full linear buffer")
                }
                cloudEnc.setComputePipelineState(cloudHistLinearPipeline)
                cloudEnc.setBuffer(composeParamBuf, offset: 0, index: 0)
                cloudEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 1)
                cloudEnc.setBuffer(cloudHistBuf, offset: 0, index: 2)
            } else {
                guard let collisionBufferForCompose else {
                    fail("gpu-full-compose cloud histogram missing collision buffer")
                }
                cloudEnc.setComputePipelineState(activeCloudHistPipeline)
                cloudEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                cloudEnc.setBuffer(composeParamBuf, offset: 0, index: 1)
                cloudEnc.setBuffer(collisionBufferForCompose, offset: 0, index: 2)
                cloudEnc.setBuffer(cloudHistBuf, offset: 0, index: 3)
            }
            cloudEnc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: tgCloud1D)
            cloudEnc.endEncoding()
            let cloudSolveEnc = cloudCmd.makeComputeCommandEncoder()!
            cloudSolveEnc.setComputePipelineState(solveCloudStatsPipeline)
            cloudSolveEnc.setBuffer(solveParamBuf, offset: 0, index: 0)
            cloudSolveEnc.setBuffer(cloudHistBuf, offset: 0, index: 1)
            cloudSolveEnc.setBuffer(composeParamBuf, offset: 0, index: 2)
            cloudSolveEnc.setBuffer(solveResultBuf, offset: 0, index: 3)
            cloudSolveEnc.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
            cloudSolveEnc.endEncoding()
            cloudCmd.commit()
            try cloudCmd.finish("compose")

            let cloudResult = solveResultBuf.contents().bindMemory(to: ComposeSolveResult.self, capacity: 1).pointee
            globalCloudQ10 = cloudResult.cloudQ10
            globalCloudQ90 = cloudResult.cloudQ90
            globalCloudInvSpan = 1.0 / max(globalCloudQ90 - globalCloudQ10, 1e-6)
            exposureDebugCloudSamples = cloudResult.cloudSamples
            let cloudDone = input.totalPixels + count
            let cloudNow = Date().timeIntervalSince1970
            if cloudDone >= nextProgressMark || (cloudNow - lastProgressPrint) >= 0.5 {
                emitETAProgress(min(cloudDone, input.totalOps), input.totalOps, "gpu_prepass", "task=cloud_hist_full_frame")
                lastProgressPrint = cloudNow
                while nextProgressMark <= cloudDone { nextProgressMark += input.progressStep }
            }

            memset(lumHistBuf.contents(), 0, lumHistBytes)
            if let composeLinearFullBuf {
                let lumCmd = queue.makeCommandBuffer()!
                if !input.directLinearEnabled {
                    guard let collisionBufferForCompose else {
                        fail("gpu-full-compose linear prepass missing collision buffer")
                    }
                    let linearEnc = lumCmd.makeComputeCommandEncoder()!
                    linearEnc.setComputePipelineState(activeComposeLinearPipeline)
                    linearEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                    linearEnc.setBuffer(composeParamBuf, offset: 0, index: 1)
                    linearEnc.setBuffer(collisionBufferForCompose, offset: 0, index: 2)
                    linearEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 3)
                    linearEnc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: tgLinear1D)
                    linearEnc.endEncoding()
                }
                let lumEnc = lumCmd.makeComputeCommandEncoder()!
                lumEnc.setComputePipelineState(lumHistLinearPipeline)
                lumEnc.setBuffer(composeParamBuf, offset: 0, index: 0)
                lumEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 1)
                lumEnc.setBuffer(lumHistBuf, offset: 0, index: 2)
                lumEnc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: tgLum1D)
                lumEnc.endEncoding()
                let lumSolveEnc = lumCmd.makeComputeCommandEncoder()!
                lumSolveEnc.setComputePipelineState(solveExposurePipeline)
                lumSolveEnc.setBuffer(solveParamBuf, offset: 0, index: 0)
                lumSolveEnc.setBuffer(lumHistBuf, offset: 0, index: 1)
                lumSolveEnc.setBuffer(composeParamBuf, offset: 0, index: 2)
                lumSolveEnc.setBuffer(solveResultBuf, offset: 0, index: 3)
                lumSolveEnc.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
                lumSolveEnc.endEncoding()
                lumCmd.commit()
                try lumCmd.finish("compose")
            } else if let composeLinearTileBuf {
                guard let lumTileParamBuf = device.makeBuffer(length: MemoryLayout<ComposeParams>.stride, options: .storageModeShared) else {
                    fail("failed to allocate tiled luminance prepass param buffer")
                }
                var pty = 0
                var prepassTileIndex = 0
                var prepassPixels = 0
                let composeTileTotal = max(1, (height + composeRows - 1) / composeRows)
                while pty < height {
                    let tileH = min(composeRows, height - pty)
                    let tileW = width
                    let tileCount = tileW * tileH
                    let srcOffsetBytes = pty * width * stride
                    composeParamsTemplate.tileWidth = UInt32(tileW)
                    composeParamsTemplate.tileHeight = UInt32(tileH)
                    composeParamsTemplate.srcOffsetX = 0
                    composeParamsTemplate.srcOffsetY = UInt32(pty)
                    composeParamsTemplate.outTileWidth = UInt32(tileW / downsampleArg)
                    composeParamsTemplate.outTileHeight = UInt32(tileH / downsampleArg)
                    composeParamsTemplate.outOffsetX = 0
                    composeParamsTemplate.outOffsetY = UInt32((height - pty - tileH) / downsampleArg)
                    composeParamsTemplate.cloudQ10 = globalCloudQ10
                    composeParamsTemplate.cloudInvSpan = globalCloudInvSpan
                    updateBuffer(lumTileParamBuf, with: &composeParamsTemplate)

                    let tileCmd = queue.makeCommandBuffer()!
                    let linearEnc = tileCmd.makeComputeCommandEncoder()!
                    linearEnc.setComputePipelineState(activeComposeLinearTilePipeline)
                    linearEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                    linearEnc.setBuffer(lumTileParamBuf, offset: 0, index: 1)
                    linearEnc.setBuffer(frameResources.collisionBuffer, offset: srcOffsetBytes, index: 2)
                    linearEnc.setBuffer(composeLinearTileBuf, offset: 0, index: 3)
                    linearEnc.dispatchThreads(MTLSize(width: tileCount, height: 1, depth: 1), threadsPerThreadgroup: tgLinearTile1D)
                    linearEnc.endEncoding()

                    let lumEnc = tileCmd.makeComputeCommandEncoder()!
                    lumEnc.setComputePipelineState(lumHistLinearTileCloudPipeline)
                    lumEnc.setBuffer(lumTileParamBuf, offset: 0, index: 0)
                    lumEnc.setBuffer(composeLinearTileBuf, offset: 0, index: 1)
                    lumEnc.setBuffer(lumHistBuf, offset: 0, index: 2)
                    lumEnc.dispatchThreads(MTLSize(width: tileCount, height: 1, depth: 1), threadsPerThreadgroup: tgLumTile1D)
                    lumEnc.endEncoding()
                    tileCmd.commit()
                    try tileCmd.finish("compose")

                    prepassPixels += tileCount
                    prepassTileIndex += 1
                    let doneAll = input.totalPixels + count + prepassPixels
                    let now = Date().timeIntervalSince1970
                    if doneAll >= nextProgressMark || (now - lastProgressPrint) >= 0.5 {
                        emitETAProgress(min(doneAll, input.totalOps), input.totalOps, "gpu_prepass", "task=hdr32_luma_hist tile=\(prepassTileIndex)/\(composeTileTotal)")
                        lastProgressPrint = now
                        while nextProgressMark <= doneAll { nextProgressMark += input.progressStep }
                    }
                    pty += tileH
                }
                let lumSolveCmd = queue.makeCommandBuffer()!
                let lumSolveEnc = lumSolveCmd.makeComputeCommandEncoder()!
                lumSolveEnc.setComputePipelineState(solveExposurePipeline)
                lumSolveEnc.setBuffer(solveParamBuf, offset: 0, index: 0)
                lumSolveEnc.setBuffer(lumHistBuf, offset: 0, index: 1)
                lumSolveEnc.setBuffer(composeParamBuf, offset: 0, index: 2)
                lumSolveEnc.setBuffer(solveResultBuf, offset: 0, index: 3)
                lumSolveEnc.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
                lumSolveEnc.endEncoding()
                lumSolveCmd.commit()
                try lumSolveCmd.finish("compose")
            } else {
                let lumCmd = queue.makeCommandBuffer()!
                let lumEnc = lumCmd.makeComputeCommandEncoder()!
                lumEnc.setComputePipelineState(lumHistPipeline)
                lumEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                lumEnc.setBuffer(composeParamBuf, offset: 0, index: 1)
                lumEnc.setBuffer(frameResources.collisionBuffer, offset: 0, index: 2)
                lumEnc.setBuffer(lumHistBuf, offset: 0, index: 3)
                lumEnc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: tgLum1D)
                lumEnc.endEncoding()
                let lumSolveEnc = lumCmd.makeComputeCommandEncoder()!
                lumSolveEnc.setComputePipelineState(solveExposurePipeline)
                lumSolveEnc.setBuffer(solveParamBuf, offset: 0, index: 0)
                lumSolveEnc.setBuffer(lumHistBuf, offset: 0, index: 1)
                lumSolveEnc.setBuffer(composeParamBuf, offset: 0, index: 2)
                lumSolveEnc.setBuffer(solveResultBuf, offset: 0, index: 3)
                lumSolveEnc.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
                lumSolveEnc.endEncoding()
                lumCmd.commit()
                try lumCmd.finish("compose")
            }

            let lumResult = solveResultBuf.contents().bindMemory(to: ComposeSolveResult.self, capacity: 1).pointee
            composeExposure = lumResult.exposure
            exposureDebugP50 = lumResult.p50
            exposureDebugPHigh = lumResult.p995
            exposureDebugPMid = lumResult.pMid
            exposureDebugLumSamples = lumResult.lumSamples
            if exposureSettings.midQuantile > 0.0 {
                print("lum(hist) p50=\(lumResult.p50), p\(Int(exposureSettings.midQuantile * 100))=\(lumResult.pMid), p99.5=\(lumResult.p995), samples=\(lumResult.lumSamples), exposureBoost<=\(exposureSettings.maxExposureBoost)")
            } else {
                print("lum(hist) p50=\(lumResult.p50), p99.5=\(lumResult.p995), samples=\(lumResult.lumSamples)")
            }
            let lumDone = input.totalPixels + composePrepassOpsTarget
            let lumNow = Date().timeIntervalSince1970
            if lumDone >= nextProgressMark || (lumNow - lastProgressPrint) >= 0.5 {
                emitETAProgress(min(lumDone, input.totalOps), input.totalOps, "gpu_prepass", "task=luma_hist_full_frame")
                lastProgressPrint = lumNow
                while nextProgressMark <= lumDone { nextProgressMark += input.progressStep }
            }
        } else if !input.directLinearEnabled, let composeLinearFullBuf {
            // Fixed/photographic exposure takes the same collision -> HDR32 ->
            // composeBHLinear route as auto exposure, so the record encoding,
            // cloud resolve, sky, and camera/eye optics run through one
            // implementation regardless of the exposure mode.
            guard let collisionBufferForCompose else {
                fail("gpu-full-compose linear prepass missing collision buffer")
            }
            let linearCmd = queue.makeCommandBuffer()!
            let linearEnc = linearCmd.makeComputeCommandEncoder()!
            linearEnc.setComputePipelineState(activeComposeLinearPipeline)
            linearEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
            linearEnc.setBuffer(composeParamBuf, offset: 0, index: 1)
            linearEnc.setBuffer(collisionBufferForCompose, offset: 0, index: 2)
            linearEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 3)
            linearEnc.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: tgLinear1D)
            linearEnc.endEncoding()
            linearCmd.commit()
            try linearCmd.finish("compose")
        }

        let solvedComposeParams = composeParamBuf.contents().bindMemory(to: ComposeParams.self, capacity: 1).pointee
        globalCloudQ10 = solvedComposeParams.cloudQ10
        globalCloudInvSpan = solvedComposeParams.cloudInvSpan
        globalCloudQ90 = globalCloudQ10 + (globalCloudInvSpan > 0 ? (1.0 / globalCloudInvSpan) : 1.0)
        composeExposure = solvedComposeParams.exposure
        composeParamsTemplate = solvedComposeParams
        print("compose cloud normalization q10=\(globalCloudQ10) q90=\(globalCloudQ90)")
        print("exposure=\(composeExposure) (auto=\(autoExposureEnabled), mode=gpu-full-compose)")

        let resolvedEye = RenderEyePhotometric.resolve(
            config: config,
            cameraModelID: composeCameraModelID,
            p50: exposureDebugP50.map(Double.init),
            p995: exposureDebugPHigh.map(Double.init)
        )
        if runtime.mriPreviewEyeCompose && resolvedEye == nil {
            fail("dedicated MRI PreviewRelease eye compose requires a resolved physiological eye state; restart with the generic compose contract")
        }
        if let eye = resolvedEye {
            composeExposure = Float(eye.ndLinear)
            composeParamsTemplate.exposure = composeExposure
            composeParamsTemplate.eyeParams = eye.eyeParams
            updateBuffer(composeParamBuf, with: &composeParamsTemplate)
            print(eye.summary)
        }
        // Camera bloom is presentation only: zero in analysis compose.
        composeParamsTemplate.cameraBloomStrength = (composeAnalysisMode == 0) ? config.cameraBloomStrengthArg : 0
        composeParamsTemplate.cameraBloomRadiusPx = config.cameraBloomRadiusArg
        updateBuffer(composeParamBuf, with: &composeParamsTemplate)

        // Physical camera (doc 31): lens and sensor replace the pyramid
        // effects; composeBHLinear then only shades the exposed frame.
        var presentedLinearBuf = composeLinearFullBuf
        if config.physicalCameraEnabled {
            guard let composeLinearFullBuf, fullComposeOutBuf != nil else {
                fail("--look \(config.composeLook) needs the full-frame linear compose route; this render composes tile by tile")
            }
            let sensor = try RenderPhysicalCamera.expose(
                runtime: runtime, config: config, params: composeParamsTemplate, linear: composeLinearFullBuf
            )
            presentedLinearBuf = sensor.linear
            composeExposure = sensor.exposure
            var sensorParams = sensor.params
            updateBuffer(composeParamBuf, with: &sensorParams)
        }

        var rgb = [UInt8](repeating: 0, count: outWidth * outHeight * 3)
        let composePixelOps = outWidth * outHeight

        // Lens-effect blur pyramid (PSF wing, aperture diffraction, cinematic
        // flare) for the full-frame linear route. Other routes keep the
        // legacy tap gathers in the tile/collision compose kernels.
        let pyramidDummy = device.makeBuffer(length: 16, options: .storageModePrivate)!
        var pyrLinBuf: MTLBuffer = pyramidDummy
        var pyrBrightBuf: MTLBuffer = pyramidDummy
        var pyrGlowBuf: MTLBuffer = pyramidDummy
        var diffFarBuf: MTLBuffer = pyramidDummy
        if config.physicalCameraEnabled {
            // No pyramid: composeBHLinear returns before reading it at PSF 0.
        } else if let composeLinearFullBuf {
            let layout = composePyramidLayout(width: width, height: height)
            let bytes = max(layout.totalTexels, 1) * MemoryLayout<SIMD4<Float>>.stride
            guard let l = device.makeBuffer(length: bytes, options: .storageModePrivate),
                  let b = device.makeBuffer(length: bytes, options: .storageModePrivate),
                  let g = device.makeBuffer(length: bytes, options: .storageModePrivate),
                  let pyrCmd = queue.makeCommandBuffer() else {
                fail("failed to allocate compose lens pyramid (\(3 * bytes) bytes)")
            }
            pyrLinBuf = l; pyrBrightBuf = b; pyrGlowBuf = g
            let far = makeDiffractionFarBuffer(device: device, width: width, height: height,
                                               active: config.cameraDiffractionParams.x > 1e-6)
            if let far { diffFarBuf = far }
            encodeComposePyramid(
                runtime: runtime, command: pyrCmd, layout: layout,
                composeParams: composeParamBuf, linear: composeLinearFullBuf,
                pyrLin: l, pyrBright: b, pyrGlow: g, diffractionFar: far
            )
            pyrCmd.commit()
            try pyrCmd.finish("lens")
        } else if config.cameraFlareStrengthArg > 1e-6 || config.cameraDiffractionParams.x > 1e-6 {
            print("info: lens flare/diffraction use the legacy tap gather on this tiled compose route")
        }
        if composeLinearFullBuf == nil && config.cameraBloomStrengthArg > 1e-6 {
            print("warn: --camera-bloom needs the full-frame linear compose route; ignored on this route")
        }

        // 16-bit output (--image-bit-depth 16 or --video-out) comes from the
        // full-frame composeBHLinear dispatch only.
        let want16 = config.imageBitDepth == 16 || RenderOutputs.videoEncoder != nil
        var rgb16: [UInt16]? = nil
        if let fullComposeOutBuf {
            let composeCmd = queue.makeCommandBuffer()!
            let composeEnc = composeCmd.makeComputeCommandEncoder()!
            var out16Buf: MTLBuffer? = nil
            if let composeLinearFullBuf = presentedLinearBuf {
                composeEnc.setComputePipelineState(composeBHLinearPipeline)
                composeEnc.setBuffer(composeParamBuf, offset: 0, index: 0)
                composeEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 1)
                composeEnc.setBuffer(fullComposeOutBuf, offset: 0, index: 2)
                composeEnc.setBuffer(pyrLinBuf, offset: 0, index: 3)
                composeEnc.setBuffer(pyrBrightBuf, offset: 0, index: 4)
                composeEnc.setBuffer(pyrGlowBuf, offset: 0, index: 5)
                composeEnc.setBuffer(diffFarBuf, offset: 0, index: 6)
                if want16 {
                    out16Buf = device.makeBuffer(length: outWidth * outHeight * 8, options: .storageModeShared)
                }
                bindOut16(composeEnc, device: device, buffer: out16Buf, hdr: hdrConfig(config))
            } else {
                composeEnc.setComputePipelineState(composePipeline)
                composeEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                composeEnc.setBuffer(composeParamBuf, offset: 0, index: 1)
                composeEnc.setBuffer(collisionBufferForCompose, offset: 0, index: 2)
                composeEnc.setBuffer(fullComposeOutBuf, offset: 0, index: 3)
            }
            composeEnc.dispatchThreads(MTLSize(width: outWidth, height: outHeight, depth: 1), threadsPerThreadgroup: tg)
            composeEnc.endEncoding()
            composeCmd.commit()
            try composeCmd.finish("compose")
            let outPtr = fullComposeOutBuf.contents().bindMemory(to: UInt8.self, capacity: outWidth * outHeight * 4)
            var src = 0
            var dst = 0
            while dst < rgb.count {
                rgb[dst + 0] = outPtr[src + 0]
                rgb[dst + 1] = outPtr[src + 1]
                rgb[dst + 2] = outPtr[src + 2]
                src += 4
                dst += 3
            }
            if let out16Buf {
                let p16 = out16Buf.contents().bindMemory(to: UInt16.self, capacity: outWidth * outHeight * 4)
                var r = [UInt16](repeating: 0, count: outWidth * outHeight * 3)
                r.withUnsafeMutableBufferPointer { d in
                    for i in 0..<(outWidth * outHeight) {
                        d[3 * i] = p16[4 * i]; d[3 * i + 1] = p16[4 * i + 1]; d[3 * i + 2] = p16[4 * i + 2]
                    }
                }
                rgb16 = r
            }
            emitETAProgress(input.totalOps, input.totalOps, "gpu_compose", "task=compose_full_frame")
        } else {
            guard let composeTileParamBuf = device.makeBuffer(length: MemoryLayout<ComposeParams>.stride, options: .storageModeShared) else {
                fail("failed to allocate tiled compose param buffer")
            }
            guard let composeTileOutBuf = device.makeBuffer(length: maxComposeOutTileCount * 4, options: .storageModeShared) else {
                fail("failed to allocate tiled compose output buffer")
            }
            let composeTileTotal = max(1, (height + composeRows - 1) / composeRows)
            var composed = 0
            var cty = 0
            var composeTileIndex = 0
            while cty < height {
                let tileH = min(composeRows, height - cty)
                let tileW = width
                let srcOffsetBytes = cty * width * stride
                let outTileW = tileW / downsampleArg
                let outTileH = tileH / downsampleArg
                let outTileCount = outTileW * outTileH
                let outOffsetY = (height - cty - tileH) / downsampleArg
                composeParamsTemplate.tileWidth = UInt32(tileW)
                composeParamsTemplate.tileHeight = UInt32(tileH)
                composeParamsTemplate.outTileWidth = UInt32(outTileW)
                composeParamsTemplate.outTileHeight = UInt32(outTileH)
                composeParamsTemplate.srcOffsetX = 0
                composeParamsTemplate.srcOffsetY = UInt32(cty)
                composeParamsTemplate.outOffsetX = 0
                composeParamsTemplate.outOffsetY = UInt32(outOffsetY)
                composeParamsTemplate.cloudQ10 = globalCloudQ10
                composeParamsTemplate.cloudInvSpan = globalCloudInvSpan
                composeParamsTemplate.exposure = composeExposure
                updateBuffer(composeTileParamBuf, with: &composeParamsTemplate)

                let composeCmd = queue.makeCommandBuffer()!
                let composeEnc: MTLComputeCommandEncoder
                if let composeLinearFullBuf {
                    composeEnc = composeCmd.makeComputeCommandEncoder()!
                    composeEnc.setComputePipelineState(composeBHLinearPipeline)
                    composeEnc.setBuffer(composeTileParamBuf, offset: 0, index: 0)
                    composeEnc.setBuffer(composeLinearFullBuf, offset: 0, index: 1)
                    composeEnc.setBuffer(composeTileOutBuf, offset: 0, index: 2)
                    composeEnc.setBuffer(pyrLinBuf, offset: 0, index: 3)
                    composeEnc.setBuffer(pyrBrightBuf, offset: 0, index: 4)
                    composeEnc.setBuffer(pyrGlowBuf, offset: 0, index: 5)
                    composeEnc.setBuffer(diffFarBuf, offset: 0, index: 6)
                    bindOut16(composeEnc, device: device, buffer: nil)
                } else if let composeLinearTileBuf {
                    let tileCount = tileW * tileH
                    let linearEnc = composeCmd.makeComputeCommandEncoder()!
                    linearEnc.setComputePipelineState(activeComposeLinearTilePipeline)
                    linearEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                    linearEnc.setBuffer(composeTileParamBuf, offset: 0, index: 1)
                    linearEnc.setBuffer(frameResources.collisionBuffer, offset: srcOffsetBytes, index: 2)
                    linearEnc.setBuffer(composeLinearTileBuf, offset: 0, index: 3)
                    linearEnc.dispatchThreads(MTLSize(width: tileCount, height: 1, depth: 1), threadsPerThreadgroup: tgLinearTile1D)
                    linearEnc.endEncoding()

                    composeEnc = composeCmd.makeComputeCommandEncoder()!
                    composeEnc.setComputePipelineState(composeBHLinearTilePipeline)
                    composeEnc.setBuffer(composeTileParamBuf, offset: 0, index: 0)
                    composeEnc.setBuffer(composeLinearTileBuf, offset: 0, index: 1)
                    composeEnc.setBuffer(composeTileOutBuf, offset: 0, index: 2)
                } else {
                    composeEnc = composeCmd.makeComputeCommandEncoder()!
                    composeEnc.setComputePipelineState(composePipeline)
                    composeEnc.setBuffer(composeBaseBuf, offset: 0, index: 0)
                    composeEnc.setBuffer(composeTileParamBuf, offset: 0, index: 1)
                    composeEnc.setBuffer(frameResources.collisionBuffer, offset: srcOffsetBytes, index: 2)
                    composeEnc.setBuffer(composeTileOutBuf, offset: 0, index: 3)
                }
                composeEnc.dispatchThreads(MTLSize(width: outTileW, height: outTileH, depth: 1), threadsPerThreadgroup: tg)
                composeEnc.endEncoding()
                composeCmd.commit()
                try composeCmd.finish("compose")

                let outPtr = composeTileOutBuf.contents().bindMemory(to: UInt8.self, capacity: outTileCount * 4)
                for row in 0..<outTileH {
                    var dst = ((outOffsetY + row) * outWidth) * 3
                    let srcBase = row * outTileW * 4
                    for col in 0..<outTileW {
                        let s = srcBase + col * 4
                        rgb[dst + 0] = outPtr[s + 0]
                        rgb[dst + 1] = outPtr[s + 1]
                        rgb[dst + 2] = outPtr[s + 2]
                        dst += 3
                    }
                }

                composed += outTileCount
                composeTileIndex += 1
                let doneAll = input.totalPixels + composePrepassOpsTarget + composed
                let now = Date().timeIntervalSince1970
                if composed >= composePixelOps || doneAll >= nextProgressMark || (now - lastProgressPrint) >= 0.5 {
                    emitETAProgress(min(doneAll, input.totalOps), input.totalOps, "gpu_compose", "task=compose_gpu_tile tile=\(composeTileIndex)/\(composeTileTotal)")
                    lastProgressPrint = now
                    while nextProgressMark <= doneAll { nextProgressMark += input.progressStep }
                }
                cty += tileH
            }
        }

        if let auditPath = ProcessInfo.processInfo.environment[
            "BH_MRI_TRANSPORT_AUDIT_LINEAR_OUT"
        ], !auditPath.isEmpty {
            guard NSString(string: auditPath).isAbsolutePath else {
                fail("BH_MRI_TRANSPORT_AUDIT_LINEAR_OUT must be an absolute path")
            }
            guard config.realismProfileID == 7,
                  runtime.mriAtlasSourceRefreshPipeline != nil,
                  !input.directLinearEnabled,
                  autoExposureEnabled,
                  let composeLinearFullBuf else {
                fail(
                    "MRI transport raw-linear audit requires the admitted " +
                    "profile-7 full-frame collision-to-HDR path"
                )
            }
            guard let staging = device.makeBuffer(
                length: fullLinearBytes, options: .storageModeShared
            ), let command = queue.makeCommandBuffer(),
              let blit = command.makeBlitCommandEncoder() else {
                fail("failed to allocate MRI transport raw-linear audit readback")
            }
            blit.copy(
                from: composeLinearFullBuf,
                sourceOffset: 0,
                to: staging,
                destinationOffset: 0,
                size: fullLinearBytes
            )
            blit.endEncoding()
            command.commit()
            command.waitUntilCompleted()
            guard command.status == .completed else {
                throw command.error ?? NSError(
                    domain: "Blackhole", code: 158,
                    userInfo: [NSLocalizedDescriptionKey:
                        "MRI transport raw-linear audit blit failed"]
                )
            }
            try Resources.ensureParentDirectory(auditPath)
            try writeRawBuffer(
                to: URL(fileURLWithPath: auditPath),
                sourceBase: UnsafeRawPointer(staging.contents()),
                byteCount: fullLinearBytes
            )
        }

        if want16 {
            guard let rgb16 else {
                fail("--image-bit-depth 16 / --video-out need the full-frame linear compose route; this render composed tile by tile", code: 2)
            }
            try RenderOutputs.writeImage16(
                path: config.executionImageOutPath, width: outWidth, height: outHeight, rgb16: rgb16,
                hdrPQ: config.hdrOutputPQ
            )
        } else {
            try RenderOutputs.writeImage(
                path: config.executionImageOutPath,
                width: outWidth,
                height: outHeight,
                rgb: rgb
            )
        }
        print("Saved image at: \(config.executionImageOutPath)")
        try RenderOutputs.writeExposureDiagnostics(
            config: config,
            width: outWidth,
            height: outHeight,
            solveMode: "gpu-full-compose",
            resolvedExposure: composeExposure,
            settings: exposureSettings,
            p50: exposureDebugP50,
            pHigh: exposureDebugPHigh,
            pMid: exposureDebugPMid,
            luminanceSamples: exposureDebugLumSamples,
            luminanceLogMin: lumLogMin,
            luminanceLogMax: lumLogMax,
            cloudQ10: globalCloudQ10,
            cloudQ90: globalCloudQ90,
            cloudSamples: exposureDebugCloudSamples
        )

        return RenderComposeFullGPUPhaseResult(
            composeExposure: composeExposure,
            nextProgressMark: nextProgressMark,
            lastProgressPrint: lastProgressPrint
        )
    }
}
