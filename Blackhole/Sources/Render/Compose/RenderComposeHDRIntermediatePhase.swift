import Foundation
import Metal

struct RenderComposeHDRIntermediatePhaseResult {
    let composeExposure: Float
    let nextProgressMark: Int
    let lastProgressPrint: TimeInterval
}

enum RenderComposeHDRIntermediatePhase {
    static func execute(
        _ input: RenderComposePhaseInput,
        composeExposure: Float,
        nextProgressMark initialNextProgressMark: Int,
        lastProgressPrint initialLastProgressPrint: TimeInterval
    ) throws -> RenderComposeHDRIntermediatePhaseResult {
        let config = input.config
        let runtime = input.runtime
        let policy = input.policy
        let frameResources = input.frameResources
        let device = runtime.device
        let queue = runtime.queue

        let width = config.width
        let height = config.height
        let downsampleArg = config.downsampleArg
        let composeChunkArg = config.composeChunkArg
        let composeDitherArg = config.composeDitherArg
        let composeInnerEdgeArg = config.composeInnerEdgeArg
        let composeSpectralStepArg = config.composeSpectralStepArg
        let composeLookID = config.composeLookID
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
        let linearStride = policy.linearStride
        let outWidth = policy.outWidth
        let outHeight = policy.outHeight
        let linearCloudBins: UInt32 = 2048
        let linearLumBins: UInt32 = 4096
        let lumRange = config.composeExternalHDRInput
            ? (min: Float(-8.0), max: Float(8.0))
            : composeLuminanceLogRange(diskPhysicsModeID: config.diskPhysicsModeID)
        let linearLumLogMin: Float = lumRange.min
        let linearLumLogMax: Float = lumRange.max

        // The full-frame linear compose kernel (the one the GPU full-compose
        // route uses) addresses inLinear with global coordinates and reads
        // neighbours across band boundaries (PSF, eye surround, lens pyramid).
        // Bands below therefore only choose which output rows are written;
        // the composed pixels do not depend on --chunk.
        let composeBHLinearPipeline = runtime.composeBHLinearPipeline
        let lumHistLinearTileCloudPipeline = runtime.lumHistLinearTileCloudPipeline
        let solveExposurePipeline = runtime.solveExposurePipeline
        let linearURL = frameResources.linearOutputURL
        var resolvedComposeExposure = composeExposure

        print("compose path=hdr32 file intermediate (\(linearURL.path))")

        var linearGlobalCloudQ10: Float = 0.0
        var linearGlobalCloudQ90: Float = 1.0
        var linearGlobalCloudInvSpan: Float = 1.0
        var exposureDebugP50: Float?
        var exposureDebugPHigh: Float?
        var exposureDebugPMid: Float?
        var exposureDebugLumSamples: UInt32?
        // Cloud normalization is an image-statistics solve, like the exposure
        // solve: run it only with auto exposure.  Fixed/photographic exposure
        // keeps the fixed q10=0/q90=1 span, matching the full-frame and tiled
        // GPU compose phases, so a render does not change its cloud contrast
        // when large frames auto-switch to the HDR32 intermediate.
        let solveCloudNormalization =
            config.autoExposureEnabled && input.traceResult.linearCloudSampleCount > 0
        if solveCloudNormalization {
            linearGlobalCloudQ10 = input.traceResult.linearCloudHistGlobal.withUnsafeBufferPointer {
                quantileFromUniformHistogram($0, 0.08, 0.0, 1.0)
            }
            linearGlobalCloudQ90 = input.traceResult.linearCloudHistGlobal.withUnsafeBufferPointer {
                quantileFromUniformHistogram($0, 0.92, 0.0, 1.0)
            }
            linearGlobalCloudInvSpan = 1.0 / max(linearGlobalCloudQ90 - linearGlobalCloudQ10, 1e-6)
        }

        var composeParamsTemplate = ComposeParams(
            tileWidth: 0, tileHeight: 0, downsample: UInt32(downsampleArg), outTileWidth: 0, outTileHeight: 0,
            srcOffsetX: 0, srcOffsetY: 0, outOffsetX: 0, outOffsetY: 0,
            fullInputWidth: UInt32(width), fullInputHeight: UInt32(height), exposure: resolvedComposeExposure,
            dither: composeDitherArg, innerEdgeMult: composeInnerEdgeArg, spectralStep: composeSpectralStepArg,
            cloudQ10: linearGlobalCloudQ10, cloudInvSpan: linearGlobalCloudInvSpan,
            look: composeLookID, spectralEncoding: spectralEncodingID, precisionMode: composePrecisionID,
            analysisMode: composeAnalysisMode, cloudBins: linearCloudBins, lumBins: linearLumBins,
            lumLogMin: linearLumLogMin, lumLogMax: linearLumLogMax,
            cameraModel: composeCameraModelID, cameraPsfSigmaPx: composeCameraPsfSigmaArg,
            cameraReadNoise: composeCameraReadNoiseArg, cameraShotNoise: composeCameraShotNoiseArg,
            cameraFlareStrength: composeCameraFlareStrengthArg, backgroundMode: backgroundModeID,
            backgroundStarDensity: backgroundStarDensityArg, backgroundStarStrength: backgroundStarStrengthArg,
            backgroundNebulaStrength: backgroundNebulaStrengthArg, preserveHighlightColor: preserveHighlightColor,
            diskNoiseModel: input.params.diskNoiseModel,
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
        composeParamsTemplate.diskPrecisionTexture = input.params.diskPrecisionTexture

        // Catalog starfield (interpreter): the deferred sky reads it through
        // the compose parameters; resident on this queue for the phase.
        var skyCatalog: RenderSkyCatalogV1?
        if !config.skyCatalogPath.isEmpty {
            let catalog = try RenderSkyCatalogV1.attach(path: config.skyCatalogPath, device: device, queue: queue)
            catalog.apply(to: &composeParamsTemplate, gain: config.skyCatalogGainArg)
            print("\(catalog.summary) gain=\(config.skyCatalogGainArg)")
            skyCatalog = catalog
        }
        defer { skyCatalog?.detach() }

        let rawComposeRows = max(1, composeChunkArg / max(width, 1))
        var composeRows = max(downsampleArg, (rawComposeRows / downsampleArg) * downsampleArg)
        if composeRows <= 0 { composeRows = downsampleArg }
        if composeRows > height { composeRows = height }
        let composeTileTotal = max(1, (height + composeRows - 1) / composeRows)
        let maxComposeOutTileCount = (width / downsampleArg) * (composeRows / downsampleArg)

        let linearFullBytes = width * height * linearStride
        guard let linearFullBuf = device.makeBuffer(length: linearFullBytes, options: .storageModeShared) else {
            fail("failed to allocate linear32 full-frame compose input buffer (\(linearFullBytes) bytes)")
        }
        do {
            let loadHandle = try stableComposeReadHandle(
                retainedHandle: input.linearInputHandle,
                fallbackURL: linearURL
            )
            defer { try? loadHandle.close() }
            try loadHandle.seek(toOffset: 0)
            let loadChunkBytes = 64 << 20
            var loaded = 0
            while loaded < linearFullBytes {
                let want = min(loadChunkBytes, linearFullBytes - loaded)
                let data = try loadHandle.read(upToCount: want) ?? Data()
                if data.count != want {
                    throw NSError(domain: "Blackhole", code: 2, userInfo: [NSLocalizedDescriptionKey: "short read while loading linear32 compose input"])
                }
                _ = data.withUnsafeBytes { raw in
                    memcpy(linearFullBuf.contents().advanced(by: loaded), raw.baseAddress!, want)
                }
                loaded += want
            }
        }
        guard let composeParamBuf = device.makeBuffer(length: MemoryLayout<ComposeParams>.stride, options: .storageModeShared) else {
            fail("failed to allocate linear32 compose param buffer")
        }
        guard let outBuf = device.makeBuffer(length: maxComposeOutTileCount * 4, options: .storageModeShared) else {
            fail("failed to allocate linear32 compose output tile buffer")
        }

        let tg = RenderThreadgroups.twoDimensional(composeBHLinearPipeline)
        let lumTg = RenderThreadgroups.oneDimensional(lumHistLinearTileCloudPipeline)
        var rgb = [UInt8](repeating: 0, count: outWidth * outHeight * 3)
        var composed = 0
        var cty = 0
        var composeTileIndex = 0
        var nextProgressMark = initialNextProgressMark
        var lastProgressPrint = initialLastProgressPrint
        let composeOps = outWidth * outHeight
        let composePrepassOpsTarget = input.totalPixels

        if config.autoExposureEnabled {
            let lumHistBytes = Int(linearLumBins) * MemoryLayout<UInt32>.stride
            guard let lumHistBuf = device.makeBuffer(length: lumHistBytes, options: .storageModeShared) else {
                fail("failed to allocate linear32 luminance histogram buffer")
            }
            let exposureSettings = composeExposureSolveSettings(
                lookID: composeLookID,
                presentationModeID: config.presentationModeID,
                realismProfileID: realismProfileID,
                diskPhysicsModeID: config.diskPhysicsModeID,
                diskVolumeEnabled: config.diskVolumeEnabled,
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
                fail("failed to allocate linear32 exposure solve param buffer")
            }
            guard let solveResultBuf = device.makeBuffer(length: MemoryLayout<ComposeSolveResult>.stride, options: .storageModeShared) else {
                fail("failed to allocate linear32 exposure solve result buffer")
            }
            memset(lumHistBuf.contents(), 0, lumHistBytes)
            memset(solveResultBuf.contents(), 0, MemoryLayout<ComposeSolveResult>.stride)

            var pty = 0
            var prepassTileIndex = 0
            var prepassPixels = 0
            while pty < height {
                let tileH = min(composeRows, height - pty)
                let tileW = width
                let tileCount = tileW * tileH

                composeParamsTemplate.tileWidth = UInt32(tileW)
                composeParamsTemplate.tileHeight = UInt32(tileH)
                composeParamsTemplate.outTileWidth = UInt32(tileW / downsampleArg)
                composeParamsTemplate.outTileHeight = UInt32(tileH / downsampleArg)
                composeParamsTemplate.srcOffsetX = 0
                composeParamsTemplate.srcOffsetY = UInt32(pty)
                composeParamsTemplate.outOffsetX = 0
                composeParamsTemplate.outOffsetY = UInt32((height - pty - tileH) / downsampleArg)
                composeParamsTemplate.exposure = resolvedComposeExposure
                updateBuffer(composeParamBuf, with: &composeParamsTemplate)

                // A partly executed buffer may have added to the histogram.
                let histBefore = Data(bytes: lumHistBuf.contents(), count: lumHistBytes)
                try RenderGPURecovery.run(queue, "exposure-histogram", reset: {
                    histBefore.withUnsafeBytes { lumHistBuf.contents().copyMemory(from: $0.baseAddress!, byteCount: lumHistBytes) }
                }, encode: { lumCmd in
                    let lumEnc = lumCmd.makeComputeCommandEncoder()!
                    lumEnc.setComputePipelineState(lumHistLinearTileCloudPipeline)
                    lumEnc.setBuffer(composeParamBuf, offset: 0, index: 0)
                    lumEnc.setBuffer(linearFullBuf, offset: (pty * width) * linearStride, index: 1)
                    lumEnc.setBuffer(lumHistBuf, offset: 0, index: 2)
                    lumEnc.dispatchThreads(MTLSize(width: tileCount, height: 1, depth: 1), threadsPerThreadgroup: lumTg)
                    lumEnc.endEncoding()
                })

                prepassPixels += tileCount
                prepassTileIndex += 1
                let doneAll = input.totalPixels + prepassPixels
                let now = Date().timeIntervalSince1970
                if prepassPixels >= input.totalPixels || doneAll >= nextProgressMark || (now - lastProgressPrint) >= 0.5 {
                    emitETAProgress(min(doneAll, input.totalOps), input.totalOps, "gpu_prepass", "task=hdr32_luma_hist_file tile=\(prepassTileIndex)/\(composeTileTotal)")
                    lastProgressPrint = now
                    while nextProgressMark <= doneAll { nextProgressMark += input.progressStep }
                }
                pty += tileH
            }

            updateBuffer(composeParamBuf, with: &composeParamsTemplate)
            try RenderGPURecovery.run(queue, "exposure-solve") { solveCmd in
                let solveEnc = solveCmd.makeComputeCommandEncoder()!
                solveEnc.setComputePipelineState(solveExposurePipeline)
                solveEnc.setBuffer(solveParamBuf, offset: 0, index: 0)
                solveEnc.setBuffer(lumHistBuf, offset: 0, index: 1)
                solveEnc.setBuffer(composeParamBuf, offset: 0, index: 2)
                solveEnc.setBuffer(solveResultBuf, offset: 0, index: 3)
                solveEnc.dispatchThreads(MTLSize(width: 1, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 1, height: 1, depth: 1))
                solveEnc.endEncoding()
            }

            let solveResult = solveResultBuf.contents().bindMemory(to: ComposeSolveResult.self, capacity: 1).pointee
            resolvedComposeExposure = solveResult.exposure
            composeParamsTemplate.exposure = resolvedComposeExposure
            exposureDebugP50 = solveResult.p50
            exposureDebugPHigh = solveResult.p995
            exposureDebugPMid = solveResult.pMid
            exposureDebugLumSamples = solveResult.lumSamples
            if exposureSettings.midQuantile > 0.0 {
                print("lum(hist) p50=\(solveResult.p50), p\(Int(exposureSettings.midQuantile * 100))=\(solveResult.pMid), p99.5=\(solveResult.p995), mode=hdr32-file, exposureBoost<=\(exposureSettings.maxExposureBoost)")
            } else {
                print("lum(hist) p50=\(solveResult.p50), p99.5=\(solveResult.p995), mode=hdr32-file")
            }
        }

        print("exposure=\(resolvedComposeExposure) (auto=\(config.autoExposureEnabled), mode=hdr32-file)")

        let resolvedEye = RenderEyePhotometric.resolve(
            config: config,
            cameraModelID: config.composeCameraModelID,
            p50: exposureDebugP50.map(Double.init),
            p995: exposureDebugPHigh.map(Double.init)
        )
        if runtime.mriPreviewEyeCompose && resolvedEye == nil {
            fail("dedicated MRI PreviewRelease eye compose requires a resolved physiological eye state; restart with the generic compose contract")
        }
        if let eye = resolvedEye {
            resolvedComposeExposure = Float(eye.ndLinear)
            composeParamsTemplate.exposure = resolvedComposeExposure
            composeParamsTemplate.eyeParams = eye.eyeParams
            print(eye.summary)
        }
        // Camera bloom is presentation only: zero in analysis compose.
        composeParamsTemplate.cameraBloomStrength = (composeAnalysisMode == 0) ? config.cameraBloomStrengthArg : 0
        composeParamsTemplate.cameraBloomRadiusPx = config.cameraBloomRadiusArg

        // Physical camera (doc 31): lens and sensor replace the pyramid
        // effects; the bands below then shade the exposed output-size frame.
        var bandInput = linearFullBuf
        var bandWidth = width, bandHeight = height, bandRows = composeRows, bandDownsample = downsampleArg
        if config.physicalCameraEnabled {
            let sensor = try RenderPhysicalCamera.expose(
                runtime: runtime, config: config, params: composeParamsTemplate, linear: linearFullBuf
            )
            bandInput = sensor.linear
            resolvedComposeExposure = sensor.exposure
            composeParamsTemplate = sensor.params
            bandWidth = outWidth; bandHeight = outHeight
            bandRows = max(1, composeRows / downsampleArg); bandDownsample = 1
        }

        // Lens-effect pyramid (PSF wing, aperture diffraction, cinematic
        // flare) of the full frame, built in exposed units like the GPU
        // full-compose route. composeBHLinear reads it at buffers 3...5.
        let pyramidLayout = RenderComposeFullGPUPhase.composePyramidLayout(width: width, height: height)
        // The physical camera never reads the pyramid (PSF 0): bind placeholders.
        let pyramidBytes = (config.physicalCameraEnabled ? 1 : max(pyramidLayout.totalTexels, 1)) * MemoryLayout<SIMD4<Float>>.stride
        guard let pyrLinBuf = device.makeBuffer(length: pyramidBytes, options: .storageModePrivate),
              let pyrBrightBuf = device.makeBuffer(length: pyramidBytes, options: .storageModePrivate),
              let pyrGlowBuf = device.makeBuffer(length: pyramidBytes, options: .storageModePrivate) else {
            fail("failed to allocate linear32 compose lens pyramid (\(3 * pyramidBytes) bytes)")
        }
        updateBuffer(composeParamBuf, with: &composeParamsTemplate)
        let diffFar = RenderComposeFullGPUPhase.makeDiffractionFarBuffer(
            device: device, width: width, height: height,
            active: config.cameraDiffractionParams.x > 1e-6 && !config.physicalCameraEnabled
        )
        if !config.physicalCameraEnabled {
            try RenderGPURecovery.run(queue, "lens") { pyramidCmd in
                RenderComposeFullGPUPhase.encodeComposePyramid(
                    runtime: runtime, command: pyramidCmd, layout: pyramidLayout,
                    composeParams: composeParamBuf, linear: linearFullBuf,
                    pyrLin: pyrLinBuf, pyrBright: pyrBrightBuf, pyrGlow: pyrGlowBuf,
                    diffractionFar: diffFar
                )
            }
        }

        while cty < bandHeight {
            let tileH = min(bandRows, bandHeight - cty)
            let tileW = bandWidth

            let outTileW = tileW / bandDownsample
            let outTileH = tileH / bandDownsample
            let outTileCount = outTileW * outTileH
            let outOffsetY = (bandHeight - cty - tileH) / bandDownsample
            composeParamsTemplate.tileWidth = UInt32(tileW)
            composeParamsTemplate.tileHeight = UInt32(tileH)
            composeParamsTemplate.outTileWidth = UInt32(outTileW)
            composeParamsTemplate.outTileHeight = UInt32(outTileH)
            composeParamsTemplate.srcOffsetX = 0
            composeParamsTemplate.srcOffsetY = UInt32(cty)
            composeParamsTemplate.outOffsetX = 0
            composeParamsTemplate.outOffsetY = UInt32(outOffsetY)
            updateBuffer(composeParamBuf, with: &composeParamsTemplate)

            try RenderGPURecovery.run(queue, "band") { cmd in
                let enc = cmd.makeComputeCommandEncoder()!
                enc.setComputePipelineState(composeBHLinearPipeline)
                enc.setBuffer(composeParamBuf, offset: 0, index: 0)
                enc.setBuffer(bandInput, offset: 0, index: 1)
                enc.setBuffer(outBuf, offset: 0, index: 2)
                enc.setBuffer(pyrLinBuf, offset: 0, index: 3)
                enc.setBuffer(pyrBrightBuf, offset: 0, index: 4)
                enc.setBuffer(pyrGlowBuf, offset: 0, index: 5)
                enc.setBuffer(diffFar ?? pyrGlowBuf, offset: 0, index: 6)
                RenderComposeFullGPUPhase.bindOut16(enc, device: device, buffer: nil)
                enc.dispatchThreads(MTLSize(width: outTileW, height: outTileH, depth: 1), threadsPerThreadgroup: tg)
                enc.endEncoding()
            }

            let outPtr = outBuf.contents().bindMemory(to: UInt8.self, capacity: outTileCount * 4)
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
            if composed >= composeOps || doneAll >= nextProgressMark || (now - lastProgressPrint) >= 0.5 {
                emitETAProgress(min(doneAll, input.totalOps), input.totalOps, "swift_compose", "task=hdr32_compose tile=\(composeTileIndex)/\(composeTileTotal)")
                lastProgressPrint = now
                while nextProgressMark <= doneAll { nextProgressMark += input.progressStep }
            }
            cty += tileH
        }

        try RenderOutputs.writeImage(
            path: config.executionImageOutPath,
            width: outWidth,
            height: outHeight,
            rgb: rgb
        )
        print("Saved image at: \(config.executionImageOutPath)")
        let exposureSettings = composeExposureSolveSettings(
            lookID: composeLookID,
            presentationModeID: config.presentationModeID,
            realismProfileID: realismProfileID,
            diskPhysicsModeID: config.diskPhysicsModeID,
            diskVolumeEnabled: config.diskVolumeEnabled,
            exposureCompensationEV: config.autoExposureEnabled ? config.exposureEVArg : 0.0
        )
        try RenderOutputs.writeExposureDiagnostics(
            config: config,
            width: outWidth,
            height: outHeight,
            solveMode: "hdr32-file",
            resolvedExposure: resolvedComposeExposure,
            settings: exposureSettings,
            p50: exposureDebugP50,
            pHigh: exposureDebugPHigh,
            pMid: exposureDebugPMid,
            luminanceSamples: exposureDebugLumSamples,
            luminanceLogMin: linearLumLogMin,
            luminanceLogMax: linearLumLogMax,
            cloudQ10: linearGlobalCloudQ10,
            cloudQ90: linearGlobalCloudQ90,
            cloudSamples: solveCloudNormalization ? UInt32(min(input.traceResult.linearCloudSampleCount, UInt64(UInt32.max))) : nil
        )

        return RenderComposeHDRIntermediatePhaseResult(
            composeExposure: resolvedComposeExposure,
            nextProgressMark: nextProgressMark,
            lastProgressPrint: lastProgressPrint
        )
    }
}
