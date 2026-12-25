import Foundation
import Metal
import CryptoKit
import Darwin

enum RenderExecution {
    struct MRIAtlasTransportCacheValidation {
        let passed: Bool
        let checkedDiskHits: Int
        let nonSourceMismatches: Int
        let nonFiniteSourceValues: Int
        let maxTemperatureRelativeError: Float
        let maxActivityAbsoluteError: Float

        var summary: String {
            "passed=\(passed) hits=\(checkedDiskHits) nonSource=\(nonSourceMismatches) " +
            "nonFinite=\(nonFiniteSourceValues) maxTRel=\(maxTemperatureRelativeError) " +
            "maxActivityAbs=\(maxActivityAbsoluteError)"
        }
    }

    static func composeHDRInput(config: ResolvedRenderConfig, params inputParams: PackedParams, runtime: RenderRuntime) throws {
        let params = inputParams
        let policy = RenderResourcePolicy(config: config, params: params, device: runtime.device)
        let expectedBytes = policy.linearOutSize
        let inputURL = URL(fileURLWithPath: config.composeHDRInputPath)
        let attrs = try FileManager.default.attributesOfItem(atPath: inputURL.path)
        let fileBytes = (attrs[.size] as? NSNumber)?.intValue ?? 0
        guard fileBytes == expectedBytes else {
            throw NSError(
                domain: "Blackhole",
                code: 82,
                userInfo: [NSLocalizedDescriptionKey: "--compose-hdr-in size mismatch: got \(fileBytes), expected \(expectedBytes) for \(config.width)x\(config.height) float4 linear32"]
            )
        }

        print(config.renderConfigLine)
        if !config.grmhdConfigLine.isEmpty { print(config.grmhdConfigLine) }
        if !config.visibleConfigLine.isEmpty { print(config.visibleConfigLine) }
        print("compose-only hdr input=\(inputURL.path)")

        let frameResources = Resources.makeFrameResources(
            device: runtime.device,
            config: config,
            params: params,
            policy: policy,
            useDirectLinear: false,
            useInMemoryCollisions: false,
            useLinear32Intermediate: true,
            width: config.width,
            height: config.height,
            composeExposure: config.composeExposure,
            composeLookID: config.composeLookID,
            spectralEncodingID: config.spectralEncodingID,
            composePrecisionID: config.composePrecisionID,
            composeAnalysisMode: config.composeAnalysisMode,
            composeCameraModelID: config.composeCameraModelID,
            cameraProfileID: (config.composeAnalysisMode == 0) ? config.cameraProfileID : 0,
            realismProfileID: config.realismProfileID,
            composeCameraPsfSigmaArg: config.composeCameraPsfSigmaArg,
            composeCameraReadNoiseArg: config.composeCameraReadNoiseArg,
            composeCameraShotNoiseArg: config.composeCameraShotNoiseArg,
            composeCameraFlareStrengthArg: config.composeCameraFlareStrengthArg,
            backgroundModeID: config.backgroundModeID,
            backgroundStarDensityArg: config.backgroundStarDensityArg,
            backgroundStarStrengthArg: config.backgroundStarStrengthArg,
            backgroundNebulaStrengthArg: config.backgroundNebulaStrengthArg,
            preserveHighlightColor: config.preserveHighlightColor,
            downsampleArg: config.downsampleArg,
            composeDitherArg: config.composeDitherArg,
            composeInnerEdgeArg: config.composeInnerEdgeArg,
            composeSpectralStepArg: config.composeSpectralStepArg,
            tileSize: config.tileSize,
            traceInFlightOverrideArg: config.traceInFlightOverrideArg
        )

        let totalPixels = policy.count
        let composePrepassOps = config.autoExposureEnabled ? totalPixels : 0
        let composeOps = composePrepassOps + policy.outWidth * policy.outHeight
        let totalOps = max(1, totalPixels + composeOps)
        let progressStep = max(1, totalOps / 256)
        let traceResult = RenderTracePhaseResult(
            hitCount: totalPixels,
            donePixels: totalPixels,
            nextProgressMark: progressStep,
            lastProgressPrint: Date().timeIntervalSince1970,
            linearCloudHistGlobal: [UInt32](repeating: 0, count: 2048),
            linearCloudSampleCount: 0,
            worldlineTerminalCounts: [],
            terminalExpectedRays: 0,
            terminalConsistencyFailures: 0,
            terminalLedgerComplete: false,
            terminalLedgerDiagnosticExemption: "synthetic-hdr-compose-only",
            terminalAccountingScope: "synthetic-hdr-compose-only"
        )

        let result = try RenderComposeHDRIntermediatePhase.execute(
            RenderComposePhaseInput(
                config: config,
                params: params,
                runtime: runtime,
                policy: policy,
                frameResources: frameResources,
                directLinearEnabled: false,
                traceResult: traceResult,
                effectiveTile: config.tileSize,
                totalPixels: totalPixels,
                totalOps: totalOps,
                progressStep: progressStep,
                effectiveGpuFullCompose: false,
                effectiveUseLinear32Intermediate: true,
                effectiveUseInMemoryCollisions: false,
                collisionInputHandle: nil,
                linearInputHandle: nil
            ),
            composeExposure: config.composeExposure,
            nextProgressMark: progressStep,
            lastProgressPrint: Date().timeIntervalSince1970
        )
        print("compose-only exposure=\(result.composeExposure)")
        print("compose-only image=\(config.executionImageOutPath)")
    }

    /// Per-call render context: the policy / Metal resources / execution plan /
    /// file handles derived from a (config, resolution). The one-shot final render
    /// builds one, runs a single frame, and closes it. The warm `--serve` loop
    /// reuses one across frames while only the camera pose changes, rebuilding only
    /// when the frame dimensions change — for the preview path these resources do
    /// not depend on the camera (they are sized buffers + pipelines), so reuse is
    /// safe and skips the per-frame Metal allocation churn.
    struct RenderFrameContext {
        let policy: RenderResourcePolicy
        let frameResources: RenderFrameResources
        let plan: RenderExecutionPlan
        let outHandle: FileHandle?
        let linearOutHandle: FileHandle?
        let journal: RenderTraceJournal?
        let width: Int
        let height: Int
        func close() {
            try? outHandle?.close()
            try? linearOutHandle?.close()
        }
    }

    /// One-shot render: build a context, run a single frame, close. `quiet`
    /// suppresses the per-frame diagnostic prints (used by the warm serve loop so
    /// it does not spam the stdout pipe the GUI parses). Default `false` keeps the
    /// final render's output byte-for-byte and log-for-log identical.
    static func execute(config: ResolvedRenderConfig, params inputParams: PackedParams, runtime: RenderRuntime, quiet: Bool = false) throws {
        try invalidateObserverSlowLightReadbackArtifacts(config: config)
        let context = try makeFrameContext(config: config, params: inputParams, runtime: runtime, quiet: quiet, resumable: true)
        defer { context.close() }
        RenderEvents.shared?.beginRun(first: 0, total: 1)
        RenderEvents.shared?.reportConditions(config)
        RenderEvents.shared?.beginBatch(first: 0, last: 0)
        do {
            try runFrame(context, config: config, params: inputParams, runtime: runtime, quiet: quiet)
        } catch {
            if let journal = context.journal { RenderRelaunch.afterGPUFailure(error, tilesDone: journal.tilesDone) }
            throw error
        }
        context.journal?.remove()
        RenderEvents.shared?.frameCompleted(0, path: config.imageOutPath)
        RenderEvents.shared?.endBatch()
    }

    /// --disk-time-sweep: trace once, compose per frame. With a fixed camera the
    /// geodesics, hit records (r, phi_BL, retarded ct, g, mu, NT T_eff backbone)
    /// are identical in every frame; for mri-eddy-thin-disk-v1 without porosity
    /// the only time-dependent term is the compose-side flux factor
    /// comp_mri_eddy_flux_factor_v1(r, phi, ct, P.diskFlowTime). So the first
    /// frame is the ordinary render (written to --output), and each sweep frame
    /// re-runs only the compose phase (exposure solve included) on the same
    /// in-memory collision buffer with a new diskFlowTime.
    static func executeDiskTimeSweep(config: ResolvedRenderConfig, params inputParams: PackedParams, runtime: RenderRuntime) throws {
        guard config.scientificOutputTransaction == nil else {
            fail("--disk-time-sweep is not available on the paper-grade product path", code: 2)
        }
        guard !config.observerWorldlineEnabled else {
            fail("--disk-time-sweep cannot be combined with --observer-worldline", code: 2)
        }
        try invalidateObserverSlowLightReadbackArtifacts(config: config)
        let context = try makeFrameContext(config: config, params: inputParams, runtime: runtime)
        defer { context.close() }
        let plan = context.plan
        guard !plan.directLinearEnabled,
              plan.flags.effectiveUseInMemoryCollisions,
              plan.flags.effectiveGpuFullCompose,
              !plan.flags.effectiveUseLinear32Intermediate else {
            fail("--disk-time-sweep needs the in-memory collision + full-frame GPU compose route; this render uses trace path=\(plan.tracePathSummary)", code: 2)
        }

        let first = config.diskTimeSweepStart
        let total = config.diskTimeSweepTimes.count
        // Every frame shares the one trace, so the sweep is a single batch.
        RenderEvents.shared?.beginRun(first: first, total: total - first)
        RenderEvents.shared?.reportConditions(config)
        RenderEvents.shared?.beginBatch(first: first, last: total - 1)
        let traceStart = Date()
        let trace = try runFrame(context, config: config, params: inputParams, runtime: runtime)
        let traceSeconds = Date().timeIntervalSince(traceStart)

        try FileManager.default.createDirectory(
            atPath: config.diskTimeSweepDir, withIntermediateDirectories: true
        )
        var ext = (config.imageOutPath as NSString).pathExtension
        if ext.isEmpty { ext = "png" }
        var frameConfig = config
        var frameParams = inputParams
        print(String(format: "disk-time-sweep frames %d..%d of %d", first, total - 1, total))
        // Frame k's PNG is encoded and written while frame k+1 composes.
        let writer = AsyncImageWriter(maxPending: 2)
        RenderOutputs.asyncImageWriter = writer
        let video = config.videoOutPath.isEmpty ? nil : VideoEncoderPipe(
            path: config.videoOutPath, fps: config.videoFPS, crf: config.videoCRF, writer: writer
        )
        if config.hdrOutputPQ { video?.hdrPeak = config.hdrPeak }
        RenderOutputs.videoEncoder = video
        defer {
            RenderOutputs.asyncImageWriter = nil
            RenderOutputs.videoEncoder = nil
            try? writer.drain()
        }
        let sweepStart = Date()
        RenderEvents.shared?.beginPhase(.compose, total: total - first)
        for index in first..<total {
            let time = config.diskTimeSweepTimes[index]
            frameConfig.imageOutPath = (config.diskTimeSweepDir as NSString)
                .appendingPathComponent(String(format: "f%03d.%@", index, ext))
            frameConfig.diskFlowTimeArg = time
            frameParams.diskFlowTime = Float(time)
            let frameStart = Date()
            // The CLI has no run loop to drain autoreleased objects, so without
            // a per-frame pool every frame's 8-bit output image stayed alive
            // (one RGBA8 frame per sweep frame: 51 GB after 1544 4K frames).
            try autoreleasepool {
                if inputParams.diskAtlasMode == 4 {
                    // Time-evolving MRI mosaic: the transport is time-independent
                    // but the intrinsic T_eff factor is evaluated at each hit's
                    // emission time, so refresh it on the cached records first.
                    try refreshMRIAtlasSurfaceSource(
                        context, config: frameConfig, params: frameParams, runtime: runtime
                    )
                }
                try runFrame(
                    context, config: frameConfig, params: frameParams, runtime: runtime,
                    quiet: true, cachedTraceResult: trace, composeOnlyFromCachedTrace: true
                )
            }
            if let events = RenderEvents.shared {
                let path = video == nil ? frameConfig.imageOutPath : config.videoOutPath
                writer.afterWrites { events.frameCompleted(index, path: path) }
            }
            print(String(format: "disk-time-sweep frame %d t=%g compose=%.2fs -> %@",
                         index, time, Date().timeIntervalSince(frameStart), frameConfig.imageOutPath))
            fflush(stdout)
        }
        try writer.drain()
        try video?.finish()
        RenderEvents.shared?.endBatch()
        let n = total - first
        let sweepSeconds = Date().timeIntervalSince(sweepStart)
        print(String(format: "disk-time-sweep done frames=%d trace+first=%.1fs compose-total=%.1fs per-frame=%.2fs",
                     n, traceSeconds, sweepSeconds, sweepSeconds / Double(max(n, 1))))
    }

    /// Build the resolution-derived render context (policy, Metal resources, plan,
    /// output file handles). Invariant under camera-only changes.
    static func makeFrameContext(config: ResolvedRenderConfig, params inputParams: PackedParams, runtime: RenderRuntime, quiet: Bool = false, resumable: Bool = false) throws -> RenderFrameContext {
        let device = runtime.device
        let params = inputParams

        if !quiet {
            print(config.renderConfigLine)
            if !config.grmhdConfigLine.isEmpty { print(config.grmhdConfigLine) }
            if !config.visibleConfigLine.isEmpty { print(config.visibleConfigLine) }
        }

        let policy = RenderResourcePolicy(config: config, params: params, device: device)
        if config.traceHDRDirectMode == "on" && !policy.directLinearTraceSafe {
            if !quiet { print("warn: --trace-hdr-direct on ignored: \(policy.directLinearUnsafeReason)") }
        }
        let flags = RenderExecutionPlanning.makeFlags(config: config, policy: policy)
        let frameResources = Resources.makeFrameResources(
            device: device,
            config: config,
            params: params,
            policy: policy,
            useDirectLinear: flags.effectiveUseDirectLinear,
            useInMemoryCollisions: flags.effectiveUseInMemoryCollisions,
            useLinear32Intermediate: flags.effectiveUseLinear32Intermediate,
            width: config.width,
            height: config.height,
            composeExposure: config.composeExposure,
            composeLookID: config.composeLookID,
            spectralEncodingID: config.spectralEncodingID,
            composePrecisionID: config.composePrecisionID,
            composeAnalysisMode: config.composeAnalysisMode,
            composeCameraModelID: config.composeCameraModelID,
            cameraProfileID: (config.composeAnalysisMode == 0) ? config.cameraProfileID : 0,
            realismProfileID: config.realismProfileID,
            composeCameraPsfSigmaArg: config.composeCameraPsfSigmaArg,
            composeCameraReadNoiseArg: config.composeCameraReadNoiseArg,
            composeCameraShotNoiseArg: config.composeCameraShotNoiseArg,
            composeCameraFlareStrengthArg: config.composeCameraFlareStrengthArg,
            backgroundModeID: config.backgroundModeID,
            backgroundStarDensityArg: config.backgroundStarDensityArg,
            backgroundStarStrengthArg: config.backgroundStarStrengthArg,
            backgroundNebulaStrengthArg: config.backgroundNebulaStrengthArg,
            preserveHighlightColor: config.preserveHighlightColor,
            downsampleArg: config.downsampleArg,
            composeDitherArg: config.composeDitherArg,
            composeInnerEdgeArg: config.composeInnerEdgeArg,
            composeSpectralStepArg: config.composeSpectralStepArg,
            tileSize: config.tileSize,
            traceInFlightOverrideArg: config.traceInFlightOverrideArg
        )

        let plan = RenderExecutionPlanning.makePlan(
            config: config,
            params: params,
            runtime: runtime,
            policy: policy,
            frameResources: frameResources
        )

        if plan.flags.effectiveDiscardCollisionOutput && !(plan.directLinearEnabled || plan.flags.effectiveUseInMemoryCollisions || plan.flags.effectiveUseLinear32Intermediate) {
            fail("--discard-collisions is only supported with --gpu-full-compose or --linear32-intermediate/--hdr-intermediate")
        }

        if !quiet {
            print("trace path=\(plan.tracePathSummary)")
            print(memoryPlanSummary(plan.intermediatePlan))
        }

        var linearOutHandle: FileHandle? = nil
        let journal: RenderTraceJournal? =
            resumable && plan.flags.effectiveUseLinear32Intermediate && !plan.directLinearEnabled &&
            !plan.flags.effectiveUseInMemoryCollisions &&
            config.scientificOutputTransaction == nil && config.taaSamplesArg == 1 && config.adaptiveSSAATau <= 0 &&
            params.rayBundleSSAA == 0 && !config.observerWorldlineEnabled
            ? RenderTraceJournal.open(linearURL: frameResources.linearOutputURL, linearBytes: policy.linearOutSize, width: config.width)
            : nil
        if plan.flags.effectiveUseLinear32Intermediate {
            if let transaction = config.scientificOutputTransaction {
                linearOutHandle = try transaction.openPrimaryArtifactExclusive(
                    executionPath: frameResources.linearOutputURL.path,
                    expectedBytes: UInt64(policy.linearOutSize)
                )
            } else {
                // With finished tiles the file stays as it is.
                if journal?.isEmpty ?? true {
                    _ = FileManager.default.createFile(
                        atPath: frameResources.linearOutputURL.path,
                        contents: nil
                    )
                }
                linearOutHandle = try FileHandle(
                    forUpdating: frameResources.linearOutputURL
                )
                try linearOutHandle?.truncate(
                    atOffset: UInt64(policy.linearOutSize)
                )
            }
        }
        var outHandle: FileHandle? = nil
        if !plan.flags.effectiveUseInMemoryCollisions &&
            !plan.flags.effectiveDiscardCollisionOutput &&
            (
                !plan.flags.effectiveUseLinear32Intermediate ||
                config.scientificOutputTransaction != nil
            ) {
            if let transaction = config.scientificOutputTransaction {
                outHandle = try transaction.openPrimaryArtifactExclusive(
                    executionPath: frameResources.outputURL.path,
                    expectedBytes:
                        UInt64(frameResources.collisionStorageSize)
                )
            } else {
                _ = FileManager.default.createFile(
                    atPath: frameResources.outputURL.path,
                    contents: nil
                )
                outHandle = try FileHandle(
                    forUpdating: frameResources.outputURL
                )
                try outHandle?.truncate(
                    atOffset:
                        UInt64(frameResources.collisionStorageSize)
                )
            }
        }

        if !quiet {
            if plan.effectiveTile < max(config.width, config.height) {
                print("tile rendering enabled: \(plan.effectiveTile)x\(plan.effectiveTile)")
            }
            print("trace in-flight=\(frameResources.maxInFlight), slotBytes=\(frameResources.slotBytes), tiles=\(plan.traceTileTotal)")
        }

        return RenderFrameContext(
            policy: policy,
            frameResources: frameResources,
            plan: plan,
            outHandle: outHandle,
            linearOutHandle: linearOutHandle,
            journal: journal,
            width: config.width,
            height: config.height
        )
    }

    /// Run a single frame against an existing context: trace + compose + write +
    /// metadata. The context (resources/plan) is reused across warm serve frames.
    @discardableResult
    /// One trace pass's input for a frame context (shared by runFrame and the
    /// volume path-cache sweep, docs/realism/27).
    static func traceInput(
        _ context: RenderFrameContext,
        config: ResolvedRenderConfig,
        runtime: RenderRuntime,
        traceParams: PackedParams
    ) -> RenderTracePhaseInput {
        let queue = runtime.queue
        let policy = context.policy
        let frameResources = context.frameResources
        let plan = context.plan
        let outHandle = context.outHandle
        let linearOutHandle = context.linearOutHandle
        return RenderTracePhaseInput(
            queue: queue,
            params: traceParams,
            observerState: config.observerStateV1,
            ksPrimaryCandidateEnabled: config.ksPrimaryCandidateEnabled,
            observerWorldlineEnabled: config.observerWorldlineEnabled,
            observerWorldlineHeader: config.observerWorldlineHeaderV1,
            observerWorldlineSampleBuffers: frameResources.observerWorldlineSampleBufs,
            observerSlowLightReadbackBuffer:
                frameResources.observerSlowLightReadbackBuf,
            grmhdPhysicalUnits: config.grmhdPhysicalUnitsV1,
            grmhdNativeGrid: config.grmhdNativeGridV1,
            width: config.width,
            height: config.height,
            effectiveTile: plan.effectiveTile,
            traceTileTotal: plan.traceTileTotal,
            traceTilesX: plan.traceTilesX,
            traceTilesY: plan.traceTilesY,
            tg: plan.tg,
            tgLinearTile1D: plan.tgLinearTile1D,
            traceSlots: frameResources.traceSlots,
            maxInFlight: frameResources.maxInFlight,
            totalPixels: plan.totalPixels,
            totalOps: plan.totalOps,
            progressStep: plan.progressStep,
            useLinear32Intermediate: plan.flags.effectiveUseLinear32Intermediate,
            useInMemoryCollisions: plan.flags.effectiveUseInMemoryCollisions,
            directLinearEnabled: plan.directLinearEnabled,
            discardCollisionOutput: plan.flags.effectiveDiscardCollisionOutput,
            traceStride: frameResources.traceStride,
            linearStride: policy.linearStride,
            linearCloudBins: 2048,
            linearLumBins: 4096,
            linearLumLogMin: composeLuminanceLogRange(diskPhysicsModeID: config.diskPhysicsModeID).min,
            linearLumLogMax: composeLuminanceLogRange(diskPhysicsModeID: config.diskPhysicsModeID).max,
            composeExposure: config.composeExposure,
            composeDitherArg: config.composeDitherArg,
            composeInnerEdgeArg: config.composeInnerEdgeArg,
            composeSpectralStepArg: config.composeSpectralStepArg,
            composeLookID: config.composeLookID,
            spectralEncodingID: config.spectralEncodingID,
            composePrecisionID: config.composePrecisionID,
            composeAnalysisMode: config.composeAnalysisMode,
            composeCameraModelID: config.composeCameraModelID,
            cameraProfileID: (config.composeAnalysisMode == 0) ? config.cameraProfileID : 0,
            realismProfileID: config.realismProfileID,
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
            cameraFlags: config.cameraFlags,
            composeCameraPsfSigmaArg: config.composeCameraPsfSigmaArg,
            composeCameraReadNoiseArg: config.composeCameraReadNoiseArg,
            composeCameraShotNoiseArg: config.composeCameraShotNoiseArg,
            composeCameraFlareStrengthArg: config.composeCameraFlareStrengthArg,
            backgroundModeID: config.backgroundModeID,
            backgroundStarDensityArg: config.backgroundStarDensityArg,
            backgroundStarStrengthArg: config.backgroundStarStrengthArg,
            backgroundNebulaStrengthArg: config.backgroundNebulaStrengthArg,
            preserveHighlightColor: config.preserveHighlightColor,
            directLinearParamBuf: frameResources.directLinearParamBuf,
            directLinearTraceBuf: frameResources.directLinearTraceBuf,
            directLinearHitCountBuf: frameResources.directLinearHitCountBuf,
            composeBaseBufForLinear: frameResources.composeBaseBufForLinear,
            collisionBuffer: frameResources.collisionBuffer,
            collisionBase: frameResources.collisionBase,
            outHandle: outHandle,
            linearOutHandle: linearOutHandle,
            tracePipeline: plan.activeTracePipeline,
            composeLinearTilePipeline: plan.activeComposeLinearTilePipeline,
            diskAtlasTex: runtime.diskAtlasTex,
            diskVol0Tex: runtime.diskVol0Tex,
            diskVol1Tex: runtime.diskVol1Tex,
            journal: context.journal
        )
    }

    static func runFrame(
        _ context: RenderFrameContext,
        config: ResolvedRenderConfig,
        params inputParams: PackedParams,
        runtime: RenderRuntime,
        quiet: Bool = false,
        cachedTraceResult: RenderTracePhaseResult? = nil,
        refreshMRIAtlasSource: Bool = false,
        composeOnlyFromCachedTrace: Bool = false
    ) throws -> RenderTracePhaseResult {
        let queue = runtime.queue
        let params = inputParams
        let policy = context.policy
        let frameResources = context.frameResources
        let plan = context.plan
        let outHandle = context.outHandle
        let linearOutHandle = context.linearOutHandle

        // The linear-compose base buffer holds a PackedParams copy (camera basis
        // included) captured at context creation. The warm serve loop reuses the
        // context across camera-only frames, so refresh it with this frame's params
        // to keep the linear32 path camera-fresh (one-shot renders are unaffected —
        // their context is built from the same params).
        if let base = frameResources.composeBaseBufForLinear {
            var current = params
            withUnsafeBytes(of: &current) { raw in
                base.contents().copyMemory(from: raw.baseAddress!, byteCount: min(raw.count, base.length))
            }
        }

        let makeTraceInput: (PackedParams) -> RenderTracePhaseInput = { traceParams in
            traceInput(context, config: config, runtime: runtime, traceParams: traceParams)
        }

        let traceResult: RenderTracePhaseResult
        if let cachedTraceResult, composeOnlyFromCachedTrace {
            // --disk-time-sweep: the collision records from the first trace are
            // still in the in-memory buffer; their transport does not depend on
            // diskFlowTime (checked by ParamsBuilder).  Atlas mode 4 refreshes
            // its time-dependent T_eff lane in executeDiskTimeSweep first.
            traceResult = cachedTraceResult
        } else if let cachedTraceResult {
            guard refreshMRIAtlasSource else {
                throw NSError(
                    domain: "Blackhole", code: 151,
                    userInfo: [NSLocalizedDescriptionKey:
                        "cached MRI transport was requested without an intrinsic-source refresh"]
                )
            }
            try refreshMRIAtlasSurfaceSource(
                context, config: config, params: params, runtime: runtime
            )
            traceResult = cachedTraceResult
        } else if config.adaptiveSSAATau > 0 {
            guard plan.flags.effectiveUseLinear32Intermediate, !plan.directLinearEnabled,
                  !plan.flags.effectiveUseInMemoryCollisions else {
                fail("--adaptive-ssaa needs the tiled collision64 + HDR intermediate route; this render uses trace path=\(plan.tracePathSummary)", code: 2)
            }
            try runtime.mriEddyModeTable?.refresh(params: params, queue: queue, confirm: !quiet)
            traceResult = try RenderAdaptiveSSAA.run(
                tau: config.adaptiveSSAATau,
                params: params,
                width: config.width,
                height: config.height,
                linearStride: policy.linearStride,
                linearURL: frameResources.linearOutputURL,
                linearOutHandle: linearOutHandle,
                device: runtime.device,
                quiet: quiet,
                makeTraceInput: makeTraceInput
            )
        } else if config.taaSamplesArg > 1 && plan.flags.effectiveUseLinear32Intermediate {
            if !quiet { print("taa: temporal anti-aliasing enabled, samples=\(config.taaSamplesArg) (sub-pixel jitter, linear-HDR accumulation)") }
            try runtime.mriEddyModeTable?.refresh(params: params, queue: queue, confirm: !quiet)
            RenderEvents.shared?.beginPhase(.trace, total: config.width * config.height * config.taaSamplesArg)
            traceResult = try RenderTAAAccumulation.run(
                samples: config.taaSamplesArg,
                params: params,
                width: config.width,
                height: config.height,
                linearStride: policy.linearStride,
                linearURL: frameResources.linearOutputURL,
                linearOutHandle: linearOutHandle,
                makeTraceInput: makeTraceInput
            )
        } else {
            if config.taaSamplesArg > 1 && !quiet {
                print("warn: --taa-samples \(config.taaSamplesArg) ignored (requires the HDR intermediate compose path); rendering a single pass")
            }
            try runtime.mriEddyModeTable?.refresh(params: params, queue: queue, confirm: !quiet)
            RenderEvents.shared?.beginPhase(.trace, total: config.width * config.height)
            traceResult = try RenderTracePhase.execute(makeTraceInput(params))
        }
        if !composeOnlyFromCachedTrace { RenderEvents.shared?.beginPhase(.compose, total: 1) }

        if config.observerWorldlineEnabled && !config.observerWorldlineRadianceOutPath.isEmpty {
            try writeObserverWorldlineRadiance(
                path: config.observerWorldlineRadianceOutPath,
                byteCount: policy.linearOutSize,
                source: frameResources.directLinearTraceBuf,
                device: runtime.device,
                queue: runtime.queue
            )
        }
        let composeResult = try RenderComposePhase.execute(
            RenderComposePhaseInput(
                config: config,
                params: params,
                runtime: runtime,
                policy: policy,
                frameResources: frameResources,
                directLinearEnabled: plan.directLinearEnabled,
                traceResult: traceResult,
                effectiveTile: plan.effectiveTile,
                totalPixels: plan.totalPixels,
                totalOps: plan.totalOps,
                progressStep: plan.progressStep,
                effectiveGpuFullCompose: plan.flags.effectiveGpuFullCompose,
                effectiveUseLinear32Intermediate: plan.flags.effectiveUseLinear32Intermediate,
                effectiveUseInMemoryCollisions: plan.flags.effectiveUseInMemoryCollisions,
                collisionInputHandle: outHandle,
                linearInputHandle: linearOutHandle
            )
        )

        if !composeOnlyFromCachedTrace && plan.flags.effectiveUseInMemoryCollisions && !plan.flags.effectiveDiscardCollisionOutput && !plan.flags.effectiveUseLinear32Intermediate {
            guard let collisionBase = frameResources.collisionBase else {
                fail("in-memory collision buffer unexpectedly missing at flush")
            }
            try writeRawBuffer(
                to: frameResources.outputURL,
                sourceBase: UnsafeRawPointer(collisionBase),
                byteCount: frameResources.collisionStorageSize,
                scientificTransaction:
                    config.scientificOutputTransaction
            )
        }
        try outHandle?.synchronize()
        try linearOutHandle?.synchronize()

        // Publish the validation readback only after trace, compose, image,
        // exposure diagnostics, radiance, and any collision flush succeeded.
        // If the final renderer metadata write then fails, remove the timing
        // raw/PASS pair and restore the pre-linkage schedule before propagating
        // the render failure.
        var slowLightScheduleBackup: (url: URL, data: Data)?
        if config.observerWorldlineEnabled &&
            !config.observerSlowLightReadbackPath.isEmpty &&
            !config.observerWorldlineReadbackPath.isEmpty {
            let scheduleURL = URL(
                fileURLWithPath: config.observerWorldlineReadbackPath
            )
            slowLightScheduleBackup = (
                scheduleURL, try Data(contentsOf: scheduleURL)
            )
        }
        if config.observerWorldlineEnabled &&
            !config.observerSlowLightReadbackPath.isEmpty {
            try writeObserverSlowLightReadback(
                config: config,
                params: params,
                source: frameResources.observerSlowLightReadbackBuf,
                runtime: runtime
            )
        }
        let meta = RenderOutputs.makeMeta(
            config: config,
            runtime: runtime,
            composeExposure: composeResult.composeExposure,
            effectiveTile: plan.effectiveTile,
            outWidth: policy.outWidth,
            outHeight: policy.outHeight,
            collisionStride: frameResources.traceStride,
            metalTraceExecutionKernelName: plan.directLinearEnabled
                ? runtime.linearTraceKernelName
                : runtime.collisionTraceKernelName,
            worldlineTerminalCounts: traceResult.worldlineTerminalCounts,
            terminalExpectedRays: traceResult.terminalExpectedRays,
            terminalConsistencyFailures: traceResult.terminalConsistencyFailures,
            terminalLedgerComplete: traceResult.terminalLedgerComplete,
            terminalLedgerDiagnosticExemption: traceResult.terminalLedgerDiagnosticExemption,
            terminalAccountingScope: traceResult.terminalAccountingScope
        )
        do {
            try RenderOutputs.writeMetadata(
                meta: meta,
                config: config,
                outPath: config.executionOutPath,
                imageOutPath: config.executionImageOutPath,
                linear32OutPath:
                    config.executionLinear32OutPath,
                useLinear32Intermediate: plan.flags.effectiveUseLinear32Intermediate,
                discardCollisionOutput: plan.flags.effectiveDiscardCollisionOutput,
                outSize: frameResources.collisionStorageSize,
                linearOutSize: policy.linearOutSize,
                hitCount: traceResult.hitCount
            )
        } catch let metadataError {
            try? invalidateObserverSlowLightReadbackArtifacts(config: config)
            if let backup = slowLightScheduleBackup {
                do {
                    try backup.data.write(
                        to: backup.url, options: .atomic
                    )
                } catch {
                    // A failed rollback must not leave a schedule advertising
                    // a SHA for a timing pair that was just invalidated.
                    try? unlinkObserverArtifactFile(backup.url)
                }
            }
            throw metadataError
        }
        return traceResult
    }

    /// Re-evaluate only the profile-7 atlas temperature/activity lanes for a
    /// fixed full-frame CollisionInfo64 transport solution.
    static func refreshMRIAtlasSurfaceSource(
        _ context: RenderFrameContext,
        config: ResolvedRenderConfig,
        params inputParams: PackedParams,
        runtime: RenderRuntime
    ) throws {
        guard config.realismProfileID == 7,
              config.diskPhysicsModeID == 0,
              !config.visibleModeEnabled,
              config.visibleTeffModelID == 3 || config.visibleTeffModelID == 4,
              config.diskAtlasEnabled,
              inputParams.diskAtlasMode != 0,
              inputParams.diskAtlasWidth > 1,
              inputParams.diskAtlasHeight > 1,
              inputParams.diskAtlasDensityBlend > 1.0e-6,
              config.taaSamplesArg == 1,
              !config.rayBundleActive,
              !config.observerWorldlineEnabled,
              context.plan.flags.effectiveUseInMemoryCollisions,
              !context.plan.directLinearEnabled,
              !context.plan.flags.effectiveUseLinear32Intermediate,
              context.frameResources.traceStride == MemoryLayout<CollisionInfo>.stride,
              let pipeline = runtime.mriAtlasSourceRefreshPipeline,
              let collisionBuffer = context.frameResources.collisionBuffer else {
            throw NSError(
                domain: "Blackhole", code: 152,
                userInfo: [NSLocalizedDescriptionKey:
                    "MRI transport cache contract is not satisfied by this render context"]
            )
        }

        let pixelCount = context.policy.count
        let requiredBytes = pixelCount * MemoryLayout<CollisionInfo>.stride
        guard collisionBuffer.length >= requiredBytes else {
            throw NSError(
                domain: "Blackhole", code: 153,
                userInfo: [NSLocalizedDescriptionKey:
                    "MRI transport cache collision buffer is smaller than its full-frame ABI"]
            )
        }

        var params = inputParams
        params.width = UInt32(config.width)
        params.height = UInt32(config.height)
        params.fullWidth = UInt32(config.width)
        params.fullHeight = UInt32(config.height)
        params.offsetX = 0
        params.offsetY = 0

        guard let command = runtime.queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            throw NSError(
                domain: "Blackhole", code: 154,
                userInfo: [NSLocalizedDescriptionKey:
                    "failed to create MRI atlas source-refresh command"]
            )
        }
        encoder.setComputePipelineState(pipeline)
        encoder.setBytes(
            &params, length: MemoryLayout<PackedParams>.stride, index: 0
        )
        encoder.setBuffer(collisionBuffer, offset: 0, index: 1)
        encoder.setTexture(runtime.diskAtlasTex, index: 0)
        let lanes = max(
            1,
            min(
                pipeline.threadExecutionWidth,
                pipeline.maxTotalThreadsPerThreadgroup
            )
        )
        encoder.dispatchThreads(
            MTLSize(width: pixelCount, height: 1, depth: 1),
            threadsPerThreadgroup: MTLSize(width: lanes, height: 1, depth: 1)
        )
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            throw command.error ?? NSError(
                domain: "Blackhole", code: 155,
                userInfo: [NSLocalizedDescriptionKey:
                    "MRI atlas source-refresh Metal command failed"]
            )
        }
    }

    /// Admit the cache only after the refresh kernel reproduces the source lanes
    /// of a just-completed full trace at the same atlas time. Non-source fields
    /// are required to remain bitwise identical. The original trace buffer is
    /// restored before returning, including every failure path.
    static func validateMRIAtlasTransportCache(
        _ context: RenderFrameContext,
        config: ResolvedRenderConfig,
        params: PackedParams,
        runtime: RenderRuntime
    ) throws -> MRIAtlasTransportCacheValidation {
        guard let collisionBase = context.frameResources.collisionBase else {
            throw NSError(
                domain: "Blackhole", code: 156,
                userInfo: [NSLocalizedDescriptionKey:
                    "MRI transport-cache validation requires shared CollisionInfo64 storage"]
            )
        }
        let byteCount = context.policy.count * MemoryLayout<CollisionInfo>.stride
        guard context.frameResources.collisionStorageSize >= byteCount else {
            throw NSError(
                domain: "Blackhole", code: 157,
                userInfo: [NSLocalizedDescriptionKey:
                    "MRI transport-cache validation buffer size mismatch"]
            )
        }

        let baseline = Data(bytes: collisionBase, count: byteCount)
        defer {
            baseline.withUnsafeBytes { raw in
                if let source = raw.baseAddress {
                    memcpy(collisionBase, source, byteCount)
                }
            }
        }

        try refreshMRIAtlasSurfaceSource(
            context, config: config, params: params, runtime: runtime
        )

        var checkedDiskHits = 0
        var nonSourceMismatches = 0
        var nonFiniteSourceValues = 0
        var maxTemperatureRelativeError: Float = 0
        var maxActivityAbsoluteError: Float = 0
        let refreshed = collisionBase.assumingMemoryBound(to: CollisionInfo.self)

        baseline.withUnsafeBytes { raw in
            guard let source = raw.baseAddress else { return }
            let original = source.assumingMemoryBound(to: CollisionInfo.self)
            for index in 0..<context.policy.count {
                let lhs = original[index]
                let rhs = refreshed[index]

                let sameNonSource =
                    lhs.hit == rhs.hit &&
                    lhs.ct.bitPattern == rhs.ct.bitPattern &&
                    lhs.terminalStatus == rhs.terminalStatus &&
                    lhs.v_disk.x.bitPattern == rhs.v_disk.x.bitPattern &&
                    lhs.v_disk.y.bitPattern == rhs.v_disk.y.bitPattern &&
                    lhs.v_disk.z.bitPattern == rhs.v_disk.z.bitPattern &&
                    lhs.v_disk.w.bitPattern == rhs.v_disk.w.bitPattern &&
                    lhs.direct_world.x.bitPattern == rhs.direct_world.x.bitPattern &&
                    lhs.direct_world.y.bitPattern == rhs.direct_world.y.bitPattern &&
                    lhs.direct_world.z.bitPattern == rhs.direct_world.z.bitPattern &&
                    lhs.direct_world.w.bitPattern == rhs.direct_world.w.bitPattern &&
                    lhs.emit_r_norm.bitPattern == rhs.emit_r_norm.bitPattern &&
                    lhs.emit_phi.bitPattern == rhs.emit_phi.bitPattern &&
                    lhs.emit_z_norm.bitPattern == rhs.emit_z_norm.bitPattern
                if !sameNonSource { nonSourceMismatches += 1 }

                guard lhs.hit != 0,
                      lhs.terminalStatus == RayTerminalStatus.diskHit.rawValue else {
                    if lhs.T.bitPattern != rhs.T.bitPattern ||
                        lhs.noise.bitPattern != rhs.noise.bitPattern {
                        nonSourceMismatches += 1
                    }
                    continue
                }
                checkedDiskHits += 1
                guard lhs.T.isFinite, rhs.T.isFinite,
                      lhs.noise.isFinite, rhs.noise.isFinite else {
                    nonFiniteSourceValues += 1
                    continue
                }
                let tScale = max(max(abs(lhs.T), abs(rhs.T)), 1.0)
                maxTemperatureRelativeError = max(
                    maxTemperatureRelativeError, abs(lhs.T - rhs.T) / tScale
                )
                maxActivityAbsoluteError = max(
                    maxActivityAbsoluteError, abs(lhs.noise - rhs.noise)
                )
            }
        }

        let passed =
            checkedDiskHits > 0 &&
            nonSourceMismatches == 0 &&
            nonFiniteSourceValues == 0 &&
            maxTemperatureRelativeError <= 3.0e-5 &&
            maxActivityAbsoluteError <= 2.0e-5
        return MRIAtlasTransportCacheValidation(
            passed: passed,
            checkedDiskHits: checkedDiskHits,
            nonSourceMismatches: nonSourceMismatches,
            nonFiniteSourceValues: nonFiniteSourceValues,
            maxTemperatureRelativeError: maxTemperatureRelativeError,
            maxActivityAbsoluteError: maxActivityAbsoluteError
        )
    }

    /// Opt-in raw-radiance evidence for OBS-WORLDLINE-1 shutter-convergence
    /// tests. The production buffer remains private and readback-free unless
    /// the dedicated diagnostic path is explicitly requested.
    private static func writeObserverWorldlineRadiance(
        path: String,
        byteCount: Int,
        source: MTLBuffer?,
        device: MTLDevice,
        queue: MTLCommandQueue
    ) throws {
        guard byteCount > 0, let source, source.length >= byteCount,
              let staging = device.makeBuffer(length: byteCount, options: .storageModeShared),
              let command = queue.makeCommandBuffer(),
              let blit = command.makeBlitCommandEncoder() else {
            fail("failed to allocate observer worldline raw-radiance readback")
        }
        blit.copy(from: source, sourceOffset: 0, to: staging, destinationOffset: 0, size: byteCount)
        blit.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            throw command.error ?? NSError(
                domain: "Blackhole", code: 128,
                userInfo: [NSLocalizedDescriptionKey: "observer worldline raw-radiance blit failed"]
            )
        }
        let url = URL(fileURLWithPath: path)
        try FileManager.default.createDirectory(
            at: url.deletingLastPathComponent(), withIntermediateDirectories: true
        )
        let data = Data(bytes: staging.contents(), count: byteCount)
        try data.write(to: url, options: .atomic)
        print("Saved observer worldline raw radiance at:", url.path)
    }

    /// Validation-only OBS-SLOWLIGHT-TIME-1 per-ray emission-event export.
    /// The GPU buffer is separate from every stable renderer payload, bounded
    /// to 256 MiB by the host, and copied only after the complete terminal
    /// ledger has passed.
    private static func writeObserverSlowLightReadback(
        config: ResolvedRenderConfig,
        params: PackedParams,
        source: MTLBuffer?,
        runtime: RenderRuntime
    ) throws {
        let stride = MemoryLayout<ObserverSlowLightRayRecordV1>.stride
        let samplesPerRow = config.observerShutterSamplesPerRow
        let (pixels, pixelOverflow) = config.width.multipliedReportingOverflow(
            by: config.height
        )
        let (recordCount, recordOverflow) = pixels.multipliedReportingOverflow(
            by: samplesPerRow
        )
        let (byteCount, byteOverflow) = recordCount.multipliedReportingOverflow(
            by: stride
        )
        guard config.observerSourceTiming == "slow-light",
              !config.observerSlowLightReadbackPath.isEmpty,
              !pixelOverflow, !recordOverflow, !byteOverflow,
              stride == 48, recordCount > 0,
              byteCount == config.observerSlowLightReadbackBytes,
              byteCount <= 256 * 1024 * 1024,
              let source, source.length >= byteCount,
              let staging = runtime.device.makeBuffer(
                length: byteCount, options: .storageModeShared
              ),
              let command = runtime.queue.makeCommandBuffer(),
              let blit = command.makeBlitCommandEncoder() else {
            fail("invalid or unbounded observer slow-light readback contract")
        }
        blit.copy(
            from: source, sourceOffset: 0,
            to: staging, destinationOffset: 0, size: byteCount
        )
        blit.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        guard command.status == .completed else {
            throw command.error ?? NSError(
                domain: "Blackhole", code: 153,
                userInfo: [NSLocalizedDescriptionKey:
                    "observer slow-light readback blit failed"]
            )
        }

        let data = Data(bytes: staging.contents(), count: byteCount)
        var terminalCounts = [UInt32: Int]()
        var diskHitCount = 0
        var negativeDelayCount = 0
        var minimumDeltaTRayM = Float.infinity
        var maximumDeltaTRayM = -Float.infinity
        var minimumTEmitM = Float.infinity
        var maximumTEmitM = -Float.infinity
        var maximumTimingClosure = 0.0
        var maximumFixtureError = 0.0
        let fixtureEnabled = config.observerSlowLightPeriodicFixtureEnabled
        let rolling = config.observerShutterMode == "rolling"
        let records = data.withUnsafeBytes {
            $0.bindMemory(to: ObserverSlowLightRayRecordV1.self)
        }
        guard records.count == recordCount else {
            fail("observer slow-light readback record count mismatch")
        }
        for recordIndex in 0..<recordCount {
            let record = records[recordIndex]
            let pixelIndex = recordIndex / samplesPerRow
            let sampleIndex = recordIndex % samplesPerRow
            let expectedX = pixelIndex % config.width
            let expectedY = pixelIndex / config.width
            guard record.indices.x == UInt32(expectedX),
                  record.indices.y == UInt32(expectedY),
                  record.indices.z == UInt32(sampleIndex) else {
                fail("observer slow-light readback index mismatch at record \(recordIndex)")
            }
            let terminal = record.indices.w
            terminalCounts[terminal, default: 0] += 1
            guard terminal == RayTerminalStatus.diskHit.rawValue ||
                  terminal == RayTerminalStatus.horizonCapture.rawValue ||
                  terminal == RayTerminalStatus.outerEscape.rawValue else {
                fail("observer slow-light readback contains unresolved terminal \(terminal)")
            }
            let scheduleRow = rolling ? expectedY : 0
            let scheduleIndex = scheduleRow * samplesPerRow + sampleIndex
            guard scheduleIndex >= 0,
                  scheduleIndex < config.observerWorldlineSamplesV1.count else {
                fail("observer slow-light readback schedule index overflow")
            }
            let expectedTObs = config.observerWorldlineSamplesV1[
                scheduleIndex
            ].observer.eventBL.x
            let tObsScale = max(max(abs(expectedTObs), abs(record.timing.x)), 1.0)
            guard record.timing.x.isFinite,
                  abs(record.timing.x - expectedTObs) <=
                    3.0e-5 * tObsScale else {
                fail("observer slow-light readback t_obs mismatch")
            }

            if terminal == RayTerminalStatus.diskHit.rawValue {
                diskHitCount += 1
                guard record.timing.y.isFinite,
                      record.timing.z.isFinite,
                      record.timing.w.isFinite,
                      record.hit.x.isFinite, record.hit.x > 0.0,
                      record.hit.y.isFinite,
                      abs(record.hit.y - 0.5 * Float.pi) <= 2.0e-6,
                      record.hit.z.isFinite,
                      record.hit.w.isFinite, record.hit.w > 0.0 else {
                    fail("observer slow-light readback contains an invalid disk event")
                }
                let closure = abs(
                    Double(record.timing.x) + Double(record.timing.y)
                    - Double(record.timing.z)
                )
                maximumTimingClosure = max(maximumTimingClosure, closure)
                let closureScale = max(
                    max(abs(Double(record.timing.x)),
                        abs(Double(record.timing.y))),
                    max(abs(Double(record.timing.z)), 1.0)
                )
                guard closure <= 4.0e-5 * closureScale else {
                    fail("observer slow-light readback violates t_emit=t_obs+Delta t_ray")
                }
                let expectedGain: Double
                if fixtureEnabled {
                    let phase = 2.0 * Double.pi
                        * Double(record.timing.z) / 32.0
                    expectedGain = 1.0 - 0.5 * 0.08
                        * (1.0 - cos(phase))
                } else {
                    expectedGain = 1.0
                }
                let fixtureError = abs(
                    Double(record.timing.w) - expectedGain
                )
                maximumFixtureError = max(
                    maximumFixtureError, fixtureError
                )
                guard fixtureError <= 3.0e-6,
                      record.timing.w <= 1.0 + 2.0e-6,
                      record.timing.w >= 0.92 - 2.0e-6 else {
                    fail("observer slow-light periodic fixture gain mismatch")
                }
                if record.timing.y < 0.0 { negativeDelayCount += 1 }
                minimumDeltaTRayM = min(
                    minimumDeltaTRayM, record.timing.y
                )
                maximumDeltaTRayM = max(
                    maximumDeltaTRayM, record.timing.y
                )
                minimumTEmitM = min(minimumTEmitM, record.timing.z)
                maximumTEmitM = max(maximumTEmitM, record.timing.z)
            } else {
                guard record.timing.y == 0.0,
                      record.timing.z == 0.0,
                      record.timing.w == 1.0,
                      record.hit == .zero else {
                    fail("observer slow-light non-source record carries source data")
                }
            }
        }
        guard diskHitCount > 0 else {
            fail("observer slow-light readback contains no admitted disk emission event")
        }
        guard negativeDelayCount == diskHitCount else {
            fail("observer slow-light readback contains a zero or future-directed disk delay")
        }

        let url = URL(
            fileURLWithPath: config.observerSlowLightReadbackPath
        )
        let binarySHA256 = SHA256.hash(data: data).map {
            String(format: "%02x", $0)
        }.joined()
        let sidecar: [String: Any] = [
            "schema": "observerSlowLightRayReadbackV1",
            "version": 1,
            "status": "PASS",
            "path": url.path,
            "binarySHA256": binarySHA256,
            "byteOrder": "little-endian",
            "recordCount": recordCount,
            "recordStrideBytes": stride,
            "recordLayout": [
                "timing": [
                    "offset": 0, "type": "float4",
                    "lanes": "tObsM,signedDeltaTRayM,tEmitM,fixtureGain",
                ],
                "hit": [
                    "offset": 16, "type": "float4",
                    "lanes": "rM,thetaRad,phiRad,g",
                ],
                "indices": [
                    "offset": 32, "type": "uint4",
                    "lanes": "pixelX,pixelY,sampleInRow,terminalStatus",
                ],
            ],
            "dimensions": [
                "width": config.width,
                "height": config.height,
                "samplesPerRow": samplesPerRow,
            ],
            "coordinateSystem": "Boyer-Lindquist t,r,theta,phi; G=c=M=1",
            "coordinateTimeUnit": "M",
            "tGSeconds": Double(config.observerStateV1.scales.w),
            "emissionTimeEquation":
                "t_emit/M=t_obs/M+CollisionInfo.ct/(0.5*Params.rs)",
            "rayTimeConvention":
                "CollisionInfo.ct is signed c*Delta_t for backward q=-k; abs is forbidden",
            "terminalValidity":
                "timing.yz and hit are valid only when terminalStatus=1 (diskHit); terminal-gated non-disk source lanes are exact zero and fixtureGain=1",
            "periodicFixtureEnabled": fixtureEnabled,
            "periodicFixtureEquation": fixtureEnabled
                ? "A(t)=1-epsilon/2*(1-cos(2*pi*(t-t0)/period)); epsilon=0.08, period=32M, t0=0"
                : "not-active",
            "periodicFixtureSpatialDependence":
                "none: no r,phi,theta,shear,eddy,observer-direction term",
            "periodicFixtureHeatingAllowed": false,
            "observerDynamicSourceSlowLightExercised":
                fixtureEnabled,
            "terminalCounts": terminalCounts.reduce(
                into: [String: Int]()
            ) { result, item in
                result[String(item.key)] = item.value
            },
            "diskHitCount": diskHitCount,
            "negativeSignedDelayCount": negativeDelayCount,
            "minimumDeltaTRayM": diskHitCount > 0
                ? Double(minimumDeltaTRayM) : NSNull(),
            "maximumDeltaTRayM": diskHitCount > 0
                ? Double(maximumDeltaTRayM) : NSNull(),
            "minimumTEmitM": diskHitCount > 0
                ? Double(minimumTEmitM) : NSNull(),
            "maximumTEmitM": diskHitCount > 0
                ? Double(maximumTEmitM) : NSNull(),
            "maximumTimingClosureAbsM": maximumTimingClosure,
            "maximumFixtureGainAbsError": maximumFixtureError,
            "rendererProductPair": [
                "policy": runtime.productPairPolicy,
                "manifestSHA256": runtime.productPairManifestSHA256,
                "metalLibrarySHA256": runtime.metalLibrarySHA256,
                "sourceAggregateSHA256":
                    runtime.rendererSourceAggregateSHA256,
            ],
            "claimScope":
                "signed slow-light emission-event timing for the admitted FC0 analytic Page-Thorne thin surface",
            "scientificPromotion": false,
            "fullRendererScientificPromotionAllowed": false,
        ]
        let sidecarData = try JSONSerialization.data(
            withJSONObject: sidecar,
            options: [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        )
        let sidecarURL = URL(fileURLWithPath: url.path + ".json")
        var scheduleUpdate: (url: URL, data: Data)?
        if !config.observerWorldlineReadbackPath.isEmpty {
            let scheduleURL = URL(
                fileURLWithPath: config.observerWorldlineReadbackPath
            )
            let existing = try Data(contentsOf: scheduleURL)
            guard var schedule = try JSONSerialization.jsonObject(
                with: existing
            ) as? [String: Any] else {
                fail("observer worldline readback JSON is malformed")
            }
            schedule["slowLightReadbackPath"] = url.path
            schedule["slowLightReadbackSchema"] =
                "observerSlowLightRayReadbackV1"
            schedule["slowLightReadbackStrideBytes"] = stride
            schedule["slowLightReadbackSHA256"] = binarySHA256
            schedule["observerDynamicSourceSlowLightExercised"] =
                fixtureEnabled
            let updated = try JSONSerialization.data(
                withJSONObject: schedule,
                options: [
                    .prettyPrinted, .sortedKeys,
                    .withoutEscapingSlashes,
                ]
            )
            scheduleUpdate = (scheduleURL, updated)
        }

        // All parsing and physics validation above must finish before either
        // member of the raw/sidecar pair is visible. If an I/O error occurs
        // during publication, remove both members so a failed render cannot
        // leave a fresh-looking PASS pair. The schedule/raw/sidecar paths were
        // proven distinct by ObserverWorldlineFactory before any writer ran.
        do {
            try FileManager.default.createDirectory(
                at: url.deletingLastPathComponent(),
                withIntermediateDirectories: true
            )
            try data.write(to: url, options: .atomic)
            try sidecarData.write(to: sidecarURL, options: .atomic)
            if let scheduleUpdate {
                try FileManager.default.createDirectory(
                    at: scheduleUpdate.url.deletingLastPathComponent(),
                    withIntermediateDirectories: true
                )
                try scheduleUpdate.data.write(
                    to: scheduleUpdate.url, options: .atomic
                )
            }
        } catch {
            try? unlinkObserverArtifactFile(url)
            try? unlinkObserverArtifactFile(sidecarURL)
            throw error
        }
        print("Saved observer slow-light readback at:", url.path)
        print("Saved observer slow-light readback metadata at:", sidecarURL.path)
    }

    static func invalidateObserverSlowLightReadbackArtifacts(
        config: ResolvedRenderConfig
    ) throws {
        guard config.observerWorldlineEnabled,
              !config.observerSlowLightReadbackPath.isEmpty else {
            return
        }
        let rawURL = URL(
            fileURLWithPath: config.observerSlowLightReadbackPath
        )
        let sidecarURL = URL(fileURLWithPath: rawURL.path + ".json")
        let fileManager = FileManager.default
        var existingArtifacts: [URL] = []
        for url in [rawURL, sidecarURL] {
            let attributes: [FileAttributeKey: Any]
            do {
                attributes = try fileManager.attributesOfItem(
                    atPath: url.path
                )
            } catch let error as NSError
                where error.domain == NSCocoaErrorDomain
                    && (
                        error.code == NSFileNoSuchFileError
                        || error.code == NSFileReadNoSuchFileError
                    ) {
                continue
            }
            guard let type = attributes[.type] as? FileAttributeType,
                  type == .typeRegular || type == .typeSymbolicLink else {
                fail(
                    "--observer-slow-light-readback stale artifacts must be regular files or symbolic links; refusing to remove \(url.path)",
                    code: 2
                )
            }
            existingArtifacts.append(url)
        }
        // Preflight every entry before deleting any one of them, so a special
        // sidecar cannot cause a partial stale-artifact cleanup.
        for url in existingArtifacts {
            try unlinkObserverArtifactFile(url)
        }
    }

    /// POSIX unlink is deliberately non-recursive: even if a preflighted path
    /// is swapped to a directory, cleanup fails instead of deleting a tree.
    private static func unlinkObserverArtifactFile(_ url: URL) throws {
        let result = url.path.withCString { Darwin.unlink($0) }
        if result == 0 { return }
        let code = errno
        if code == ENOENT { return }
        throw POSIXError(POSIXErrorCode(rawValue: code) ?? .EIO)
    }

    private static func memoryPlanSummary(_ plan: RenderIntermediatePlan) -> String {
        let cap = plan.workingSetCapBytes > 0 ? formatBytes(plan.workingSetCapBytes) : "unknown"
        return [
            "memory plan=\(plan.kind.rawValue)",
            "persistentIntermediate=\(formatBytes(plan.persistentIntermediateBytes))",
            "collisionFull=\(formatBytes(plan.fullFrameCollisionBytes))",
            "hdrFull=\(formatBytes(plan.fullFrameLinearBytes))",
            "rgbaOut=\(formatBytes(plan.fullFrameOutputBytes))",
            "assets=\(formatBytes(plan.assetTextureBytes))",
            "traceSlots=\(plan.maxInFlight)x\(formatBytes(plan.traceSlotBytes))",
            "estimatedPeak=\(formatBytes(plan.estimatedPeakBytes))",
            "workingSetCap=\(cap)"
        ].joined(separator: ", ")
    }

    private static func formatBytes(_ bytes: Int) -> String {
        if bytes <= 0 { return "0 B" }
        let units = ["B", "KiB", "MiB", "GiB"]
        var value = Double(bytes)
        var unitIndex = 0
        while value >= 1024.0 && unitIndex < units.count - 1 {
            value /= 1024.0
            unitIndex += 1
        }
        if unitIndex == 0 {
            return "\(bytes) B"
        }
        return String(format: "%.1f %@", value, units[unitIndex])
    }
}
