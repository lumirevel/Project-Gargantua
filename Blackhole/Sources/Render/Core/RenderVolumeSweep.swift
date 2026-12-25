import Foundation
import Metal

/// `--disk-time-sweep` on the KS volume route (`mri-eddy-volume-v1`,
/// docs/realism/27).  The medium depends on time, so every frame is traced,
/// but with a fixed camera the outer geodesics do not: frames are processed in
/// batches of `--disk-time-sweep-batch`; per band of tile rows the first frame
/// of the batch traces fresh and records the path cache, the others replay it.
/// Each frame then composes from its own HDR intermediate exactly as a single
/// render does.  `BH_PATH_CACHE=0` traces every frame fresh in the same loop.
extension RenderExecution {
    static func executeVolumePathCacheSweep(
        config: ResolvedRenderConfig,
        params inputParams: PackedParams,
        runtime: RenderRuntime
    ) throws {
        guard config.scientificOutputTransaction == nil else {
            fail("--disk-time-sweep is not available on the paper-grade product path", code: 2)
        }
        guard !config.observerWorldlineEnabled else {
            fail("--disk-time-sweep cannot be combined with --observer-worldline", code: 2)
        }
        try invalidateObserverSlowLightReadbackArtifacts(config: config)
        try FileManager.default.createDirectory(
            atPath: config.diskTimeSweepDir, withIntermediateDirectories: true
        )
        var ext = (config.imageOutPath as NSString).pathExtension
        if ext.isEmpty { ext = "png" }
        let times = config.diskTimeSweepTimes
        let first = config.diskTimeSweepStart
        let batch = max(1, min(config.diskTimeSweepBatch, times.count - first))
        let cacheEnabled = config.volumePathCacheEnabled
        var cache: VolumePathCacheV1?
        let offBinding = try VolumePathCacheV1.offBinding(device: runtime.device)
        print(String(format: "disk-time-sweep frames %d..%d of %d", first, times.count - 1, times.count))
        let sweepStart = Date()
        RenderEvents.shared?.beginRun(first: first, total: times.count - first)
        RenderEvents.shared?.reportConditions(config)

        for batchStart in stride(from: first, to: times.count, by: batch) {
            // The CLI has no run loop, so without a per-batch pool every frame's
            // 8-bit output image stays alive until exit (see executeDiskTimeSweep).
            try autoreleasepool {
                let frames = Array(batchStart..<min(batchStart + batch, times.count))
                RenderEvents.shared?.beginBatch(first: batchStart, last: batchStart + frames.count - 1)
                var configs: [ResolvedRenderConfig] = []
                var frameParams: [PackedParams] = []
                var contexts: [RenderFrameContext] = []
                defer { for context in contexts { context.close() } }
                for frame in frames {
                    var frameConfig = config
                    let stem = (config.diskTimeSweepDir as NSString)
                        .appendingPathComponent(String(format: "f%03d", frame))
                    frameConfig.imageOutPath = stem + "." + ext
                    frameConfig.linear32OutPath = stem + ".hdr.f32"
                    frameConfig.diskFlowTimeArg = times[frame]
                    var params = inputParams
                    params.diskFlowTime = Float(times[frame])
                    let context = try makeFrameContext(
                        config: frameConfig, params: params, runtime: runtime,
                        quiet: frame != first
                    )
                    contexts.append(context)
                    let plan = context.plan
                    guard !plan.directLinearEnabled,
                          !plan.flags.effectiveUseInMemoryCollisions,
                          plan.flags.effectiveUseLinear32Intermediate else {
                        fail("the volume disk-time sweep needs the tiled collision64 + HDR intermediate route; this render uses trace path=\(plan.tracePathSummary)", code: 2)
                    }
                    configs.append(frameConfig)
                    frameParams.append(params)
                }
                let adaptive = config.adaptiveSSAATau > 0
                if cacheEnabled && cache == nil {
                    // Adaptive SSAA indexes rays by slot (a 1-D band of slots,
                    // a multiple of the dense chunk); otherwise by pixel rows.
                    let c = adaptive
                        ? try VolumePathCacheV1(
                            device: runtime.device, width: 1, height: config.width * config.height,
                            tile: RenderAdaptiveSSAA.chunkRays, budgetMiB: config.volumePathCacheMiB,
                            poolBytesPerRay: RenderAdaptiveSSAA.plannedPoolBytesPerRay
                        )
                        : try VolumePathCacheV1(
                            device: runtime.device, width: config.width, height: config.height,
                            tile: contexts[0].plan.effectiveTile, budgetMiB: config.volumePathCacheMiB
                        )
                    print("volume-sweep path cache: band \(c.bandRows) \(adaptive ? "ray slots" : "rows"), pool \(c.poolChunks) chunks (\(config.volumePathCacheMiB) MiB)")
                    cache = c
                }

                var results = Array(repeating: [RenderTracePhaseResult](), count: frames.count)
                if adaptive {
                    let sweepFrames = frames.indices.map { j in
                        RenderAdaptiveSSAA.SweepFrame(
                            params: frameParams[j],
                            linearURL: contexts[j].frameResources.linearOutputURL,
                            linearOutHandle: contexts[j].linearOutHandle,
                            makeTraceInput: { p in
                                traceInput(contexts[j], config: configs[j], runtime: runtime, traceParams: p)
                            }
                        )
                    }
                    let batchResults = try RenderAdaptiveSSAA.runSweepBatch(
                        tau: config.adaptiveSSAATau, frames: sweepFrames,
                        width: config.width, height: config.height,
                        linearStride: contexts[0].policy.linearStride,
                        device: runtime.device, cache: cache,
                        refreshModeTable: { p in
                            try runtime.mriEddyModeTable?.refresh(params: p, queue: runtime.queue)
                        }
                    )
                    for j in frames.indices { results[j] = [batchResults[j]] }
                }
                if !adaptive {
                    RenderEvents.shared?.beginPhase(.trace, total: config.width * config.height * frames.count)
                }
                let bandRows = cache?.bandRows ?? config.height
                var bandY = adaptive ? config.height : 0
                while bandY < config.height {
                    let bandHeight = min(bandRows, config.height - bandY)
                    cache?.resetPool()
                    for j in frames.indices {
                        try runtime.mriEddyModeTable?.refresh(params: frameParams[j], queue: runtime.queue)
                        var input = traceInput(
                            contexts[j], config: configs[j], runtime: runtime,
                            traceParams: frameParams[j]
                        )
                        input.bandOriginY = bandY
                        input.bandHeight = bandHeight
                        if let cache {
                            input.pathCache = cache.binding(
                                mode: j == 0 ? .record : .replay,
                                bandOriginY: bandY, bandHeight: bandHeight
                            )
                        } else {
                            input.pathCache = offBinding
                        }
                        results[j].append(try RenderTracePhase.execute(input))
                    }
                    if let cache, cache.chunksRequested > cache.poolChunks {
                        print("volume-sweep path cache: band y=\(bandY) asked for \(cache.chunksRequested) chunks, pool holds \(cache.poolChunks); rays beyond it trace fresh")
                    }
                    bandY += bandHeight
                }

                RenderEvents.shared?.beginPhase(.compose, total: frames.count)
                for (j, frame) in frames.enumerated() {
                    let frameStart = Date()
                    _ = try runFrame(
                        contexts[j], config: configs[j], params: frameParams[j],
                        runtime: runtime, quiet: true,
                        cachedTraceResult: mergeBandResults(results[j]),
                        composeOnlyFromCachedTrace: true
                    )
                    print(String(format: "volume-sweep frame %d t=%g compose=%.2fs -> %@",
                                 frame, times[frame], Date().timeIntervalSince(frameStart),
                                 configs[j].imageOutPath))
                    fflush(stdout)
                    RenderEvents.shared?.frameCompleted(frame, path: configs[j].imageOutPath)
                }
                RenderEvents.shared?.endBatch()
            }
        }
        print(String(format: "volume-sweep done frames=%d batch=%d cache=%@ total=%.1fs",
                     times.count - first, batch, cacheEnabled ? "on" : "off",
                     Date().timeIntervalSince(sweepStart)))
    }

    /// One frame's trace result from its bands: counts and histograms add up
    /// (each band's own ledger was already checked by RenderTracePhase).
    static func mergeBandResults(_ results: [RenderTracePhaseResult]) -> RenderTracePhaseResult {
        guard var merged = results.first else {
            fail("volume sweep produced no trace bands")
        }
        for r in results.dropFirst() {
            merged = RenderTracePhaseResult(
                hitCount: merged.hitCount + r.hitCount,
                donePixels: merged.donePixels + r.donePixels,
                nextProgressMark: r.nextProgressMark,
                lastProgressPrint: r.lastProgressPrint,
                linearCloudHistGlobal: zip(merged.linearCloudHistGlobal, r.linearCloudHistGlobal)
                    .map { $0 &+ $1 },
                linearCloudSampleCount: merged.linearCloudSampleCount + r.linearCloudSampleCount,
                worldlineTerminalCounts: zip(merged.worldlineTerminalCounts, r.worldlineTerminalCounts)
                    .map { $0 &+ $1 },
                terminalExpectedRays: merged.terminalExpectedRays + r.terminalExpectedRays,
                terminalConsistencyFailures:
                    merged.terminalConsistencyFailures + r.terminalConsistencyFailures,
                terminalLedgerComplete: merged.terminalLedgerComplete && r.terminalLedgerComplete,
                terminalLedgerDiagnosticExemption: merged.terminalLedgerDiagnosticExemption,
                terminalAccountingScope: merged.terminalAccountingScope
            )
        }
        return merged
    }
}
