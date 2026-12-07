import Foundation
import Metal

enum Renderer {
    static func render(config: inout ResolvedRenderConfig, params: PackedParams) throws {
        // Remove any earlier slow-light PASS pair before Metal setup or the
        // worldline-schedule writer can fail. RenderExecution repeats this
        // fail-safe check immediately before frame allocation to narrow the
        // filesystem TOCTOU window.
        try RenderExecution.invalidateObserverSlowLightReadbackArtifacts(
            config: config
        )
        let uploadedDiskAssetBytes =
            config.diskAtlasData.count + config.diskVolume0Data.count + config.diskVolume1Data.count
        let runtime = try RenderSetup.prepare(config: config, params: params)
        try RenderSetup.writeGRMHDUnitsReadback(config: config, runtime: runtime)
        // This flag is an explicit GPU ABI/provenance diagnostic, not a render
        // request.  Returning here prevents an unrelated max-step terminal
        // ledger (and unused compose work) from contaminating the readback
        // verdict.  Normal rendering never sets the path and is unchanged.
        if !config.grmhdUnitsReadbackPath.isEmpty { return }
        try RenderSetup.writeKSTimelikeObserverWorldlineReadback(
            config: config, runtime: runtime
        )
        if !config.ksObserverWorldlineReadbackPath.isEmpty { return }
        try RenderSetup.writeObserverWorldlineReadback(config: config, runtime: runtime)
        config.uploadedDiskAssetBytes = uploadedDiskAssetBytes
        config.diskAtlasData.removeAll(keepingCapacity: false)
        config.diskVolume0Data.removeAll(keepingCapacity: false)
        config.diskVolume1Data.removeAll(keepingCapacity: false)
        if config.volumePathCacheSweep {
            try RenderExecution.executeVolumePathCacheSweep(config: config, params: params, runtime: runtime)
            return
        }
        if !config.diskTimeSweepTimes.isEmpty {
            try RenderExecution.executeDiskTimeSweep(config: config, params: params, runtime: runtime)
            return
        }
        try RenderExecution.execute(config: config, params: params, runtime: runtime)
    }

    static func composeHDRInput(config: inout ResolvedRenderConfig, params: PackedParams) throws {
        let uploadedDiskAssetBytes =
            config.diskAtlasData.count + config.diskVolume0Data.count + config.diskVolume1Data.count
        let runtime = try RenderSetup.prepare(config: config, params: params)
        try RenderSetup.writeGRMHDUnitsReadback(config: config, runtime: runtime)
        if !config.grmhdUnitsReadbackPath.isEmpty { return }
        try RenderSetup.writeKSTimelikeObserverWorldlineReadback(
            config: config, runtime: runtime
        )
        if !config.ksObserverWorldlineReadbackPath.isEmpty { return }
        try RenderSetup.writeObserverWorldlineReadback(config: config, runtime: runtime)
        config.uploadedDiskAssetBytes = uploadedDiskAssetBytes
        config.diskAtlasData.removeAll(keepingCapacity: false)
        config.diskVolume0Data.removeAll(keepingCapacity: false)
        config.diskVolume1Data.removeAll(keepingCapacity: false)
        try RenderExecution.composeHDRInput(config: config, params: params, runtime: runtime)
    }

    /// Persistent "warm" render loop. The expensive setup (Metal pipelines, disk
    /// atlas/volume upload) runs once; then each line on stdin supplies a new
    /// camera ("camX camY camZ fov roll [seq]") and re-runs only the trace +
    /// compose, writing the same image-out each time and printing
    /// "SERVE_FRAME <seq>" when the frame is ready. Everything but the camera is
    /// fixed for the session, so changing the source/resolution restarts serve.
    static func serve(config: inout ResolvedRenderConfig, params: PackedParams) throws {
        guard config.grmhdUnitsReadbackPath.isEmpty else {
            fail("--serve cannot be combined with --grmhd-units-readback; the latter is a one-shot GPU ABI/provenance diagnostic", code: 2)
        }
        guard config.ksObserverWorldlineReadbackPath.isEmpty else {
            fail(
                "--serve cannot be combined with " +
                "--ks-observer-worldline-readback; the latter is a one-shot " +
                "GPU observer diagnostic",
                code: 2
            )
        }
        guard !config.observerWorldlineEnabled else {
            fail("--serve is not supported with --observer-worldline: warm camera/reconfiguration commands would require rebuilding and re-uploading the complete proper-time schedule; use one-shot renders", code: 2)
        }
        // Force full-frame compose for every preview frame: the tile-first legacy
        // paths corrupt / GPU-hang when this warm runtime renders at a resolution
        // other than its launch size (the refine ladder resizes each settle).
        config.serveFullFrameCompose = true
        let uploadedDiskAssetBytes =
            config.diskAtlasData.count + config.diskVolume0Data.count + config.diskVolume1Data.count
        let runtime = try RenderSetup.prepare(config: config, params: params)
        try RenderSetup.writeGRMHDUnitsReadback(config: config, runtime: runtime)
        try RenderSetup.writeObserverWorldlineReadback(config: config, runtime: runtime)
        config.uploadedDiskAssetBytes = uploadedDiskAssetBytes
        config.diskAtlasData.removeAll(keepingCapacity: false)
        config.diskVolume0Data.removeAll(keepingCapacity: false)
        config.diskVolume1Data.removeAll(keepingCapacity: false)

        var live = params
        var localConfig = config
        let rsD = config.rsD

        // Fast-interaction trace profile. While the user drags (and right after an
        // interpreter edit) the GUI asks for "fast" frames: step size x2 with the
        // step budget /2, preserving the integrated path length h*maxSteps.  The
        // former x4 profile accumulated enough binary32 Kerr constraint drift to
        // make otherwise resolvable thin-surface events fail closed for ordinary
        // orbit-camera poses. Kerr substeps stay untouched, and settled / ladder-
        // top frames still use the exact final-render integrator.
        var fullTraceH = live.h
        var fullTraceMaxSteps = live.maxSteps
        func applyTraceProfile(fast: Bool) {
            live.h = fast ? fullTraceH * 2.0 : fullTraceH
            live.maxSteps = fast ? max(64, fullTraceMaxSteps / 2) : fullTraceMaxSteps
        }

        // Reuse the resolution-derived render context across frames: only the camera
        // pose changes between most requests, so we rebuild the Metal resources/plan
        // only when width/height actually changes (e.g. a ladder step). quiet=true
        // suppresses the per-frame diagnostic prints on the stdout pipe the GUI reads.
        var frameContext: RenderExecution.RenderFrameContext?
        var ctxWidth = -1
        var ctxHeight = -1
        defer { frameContext?.close() }

        // Last camera/resolution the GUI requested. A `reconfig` (interpreter-only
        // change: exposure / look / eye) re-renders this same view with the new
        // compose settings, so the user sees a Lightroom-style instant adjustment
        // instead of paying a full process relaunch + re-warm.
        var lastCam: (cx: Double, cy: Double, cz: Double, fov: Double, roll: Double, w: Int, h: Int)?

        // Profile-7 time playback may retain a fixed geodesic transport result
        // and refresh only the atlas-backed intrinsic source. A cache entry is
        // bound to the exact camera, resolution, metric, source geometry,
        // integrator, and observer that produced it. Every non-time command
        // invalidates that binding. Full-quality transport may satisfy a fast
        // request; fast transport is never promoted to a full-quality frame.
        let mriTransportCacheDisabled =
            ProcessInfo.processInfo.environment["BH_MRI_DISABLE_TRANSPORT_CACHE"] == "1" ||
            runtime.mriAtlasSourceRefreshPipeline == nil
        var mriTransportCacheRejected = false
        var cachedTraceResult: RenderTracePhaseResult?
        var cachedTransportFullQuality = false

        func invalidateMRITransportCache() {
            cachedTraceResult = nil
            cachedTransportFullQuality = false
        }

        func cacheDiagnostic(_ message: String) {
            FileHandle.standardError.write(Data(
                "mri-transport-cache \(message)\n".utf8
            ))
        }

        func updateAtlasTexture(
            time: Double,
            config atlasConfig: ResolvedRenderConfig,
            params atlasParams: PackedParams
        ) throws {
            guard time.isFinite else {
                throw NSError(
                    domain: "Blackhole", code: 161,
                    userInfo: [NSLocalizedDescriptionKey:
                        "MRI atlas playback time must be finite"]
                )
            }
            guard let data = ParamsBuilderAssets.interpolatedAtlasData(
                frames: atlasConfig.diskAtlasStackFrames,
                times: atlasConfig.diskAtlasStackTimes,
                time: time
            ) else {
                throw NSError(
                    domain: "Blackhole", code: 158,
                    userInfo: [NSLocalizedDescriptionKey:
                        "MRI atlas interpolation failed; refusing to acknowledge a stale playback frame"]
                )
            }
            let width = Int(max(atlasParams.diskAtlasWidth, 1))
            let height = Int(max(atlasParams.diskAtlasHeight, 1))
            guard width == runtime.diskAtlasTex.width,
                  height == runtime.diskAtlasTex.height else {
                throw NSError(
                    domain: "Blackhole", code: 162,
                    userInfo: [NSLocalizedDescriptionKey:
                        "MRI atlas dimensions \(width)x\(height) do not match the warm texture \(runtime.diskAtlasTex.width)x\(runtime.diskAtlasTex.height)"]
                )
            }
            let rowBytes = width * MemoryLayout<SIMD4<Float>>.stride
            let expectedBytes = rowBytes * height
            guard data.count == expectedBytes else {
                throw NSError(
                    domain: "Blackhole", code: 159,
                    userInfo: [NSLocalizedDescriptionKey:
                        "MRI atlas interpolation produced \(data.count) bytes; expected \(expectedBytes)"]
                )
            }
            try data.withUnsafeBytes { raw in
                guard let base = raw.baseAddress else {
                    throw NSError(
                        domain: "Blackhole", code: 160,
                        userInfo: [NSLocalizedDescriptionKey:
                            "MRI atlas interpolation produced no readable payload"]
                    )
                }
                runtime.diskAtlasTex.replace(
                    region: MTLRegionMake2D(0, 0, width, height),
                    mipmapLevel: 0,
                    withBytes: base,
                    bytesPerRow: rowBytes
                )
            }
        }

        func renderAndSignal(
            _ seq: String,
            fast: Bool = false,
            preferCachedTransport: Bool = false,
            forceFullRetrace: Bool = false
        ) {
            do {
                var frameRoute = "full-trace"
                if frameContext == nil || ctxWidth != localConfig.width || ctxHeight != localConfig.height {
                    frameContext?.close()
                    frameContext = try RenderExecution.makeFrameContext(config: localConfig, params: live, runtime: runtime, quiet: true)
                    ctxWidth = localConfig.width
                    ctxHeight = localConfig.height
                    invalidateMRITransportCache()
                }
                guard let context = frameContext else { return }

                let cachedQualitySatisfiesRequest =
                    cachedTransportFullQuality || fast
                let mayUseCache =
                    preferCachedTransport &&
                    !forceFullRetrace &&
                    !mriTransportCacheDisabled &&
                    !mriTransportCacheRejected &&
                    cachedTraceResult != nil &&
                    cachedQualitySatisfiesRequest

                if mayUseCache, let cachedTraceResult {
                    do {
                        try RenderExecution.runFrame(
                            context,
                            config: localConfig,
                            params: live,
                            runtime: runtime,
                            quiet: true,
                            cachedTraceResult: cachedTraceResult,
                            refreshMRIAtlasSource: true
                        )
                        cacheDiagnostic(
                            "hit seq=\(seq) quality=\(cachedTransportFullQuality ? "full" : "fast")"
                        )
                        frameRoute = "cache-hit"
                    } catch {
                        // A cache failure must never become a stale or partially
                        // refreshed frame. Permanently reject it for this serve
                        // session and immediately replace the frame with a full
                        // retrace under the requested quality.
                        mriTransportCacheRejected = true
                        invalidateMRITransportCache()
                        cacheDiagnostic(
                            "refresh-failed seq=\(seq) fallback=full error=\(error)"
                        )
                        let traced = try RenderExecution.runFrame(
                            context,
                            config: localConfig,
                            params: live,
                            runtime: runtime,
                            quiet: true
                        )
                        // Rejection is sticky: do not silently re-admit after a
                        // failed refresh in the same warm process.
                        _ = traced
                        frameRoute = "fallback-full-retrace"
                    }
                } else {
                    if preferCachedTransport {
                        let reason: String
                        if forceFullRetrace {
                            reason = "forced"
                        } else if mriTransportCacheDisabled {
                            reason = "disabled"
                        } else if mriTransportCacheRejected {
                            reason = "rejected"
                        } else if cachedTraceResult == nil {
                            reason = "empty"
                        } else {
                            reason = "fast-cannot-satisfy-full"
                        }
                        cacheDiagnostic("miss seq=\(seq) reason=\(reason)")
                    }
                    let traced = try RenderExecution.runFrame(
                        context,
                        config: localConfig,
                        params: live,
                        runtime: runtime,
                        quiet: true
                    )
                    if forceFullRetrace {
                        frameRoute = "forced-full-retrace"
                    } else if preferCachedTransport && mriTransportCacheDisabled {
                        frameRoute = "disabled-full-retrace"
                    } else if preferCachedTransport && mriTransportCacheRejected {
                        frameRoute = "rejected-full-retrace"
                    } else {
                        frameRoute = "full-trace"
                    }
                    if !mriTransportCacheDisabled && !mriTransportCacheRejected {
                        do {
                            let validation =
                                try RenderExecution.validateMRIAtlasTransportCache(
                                    context,
                                    config: localConfig,
                                    params: live,
                                    runtime: runtime
                                )
                            if validation.passed {
                                cachedTraceResult = traced
                                cachedTransportFullQuality = !fast
                                cacheDiagnostic(
                                    "admitted seq=\(seq) quality=\(!fast ? "full" : "fast") \(validation.summary)"
                                )
                            } else {
                                mriTransportCacheRejected = true
                                invalidateMRITransportCache()
                                cacheDiagnostic(
                                    "validation-failed seq=\(seq) fallback=future-full \(validation.summary)"
                                )
                            }
                        } catch {
                            mriTransportCacheRejected = true
                            invalidateMRITransportCache()
                            cacheDiagnostic(
                                "validation-error seq=\(seq) fallback=future-full error=\(error)"
                            )
                        }
                    }
                }
                // The suffix is backward compatible with the GUI (it consumes
                // only the sequence token) and lets validators prove which
                // transport route produced the acknowledged frame.
                print("SERVE_FRAME \(seq) \(frameRoute)")
            } catch {
                print("SERVE_ERROR \(seq) \(error)")
            }
            fflush(stdout)
        }

        print("SERVE_READY")
        fflush(stdout)
        renderAndSignal("0") // initial frame at the camera/resolution from the launch args

        // Request format: "camX camY camZ fov roll width height [seq] [fast]". The
        // disk atlas and pipelines are resolution-independent, so width/height may
        // vary per request — letting the GUI render low-res while orbiting and
        // a sharper frame once it settles, all in one warm session. A trailing
        // "fast" renders with the drag-grade trace profile (see applyTraceProfile).
        while let line = readLine(strippingNewline: true) {
            let trimmed = line.trimmingCharacters(in: .whitespaces)
            if trimmed.isEmpty { continue }
            if trimmed == "quit" || trimmed == "q" { break }

            // "time <phase> [seq] [fast]": interpolate the data-backed atlas stack in
            // shared texture memory and render the current camera without
            // rebuilding Metal pipelines or reloading source files.
            if trimmed.hasPrefix("time ") || trimmed.hasPrefix("time-retrace ") {
                let comps = trimmed.split(separator: " ").map(String.init)
                guard comps.count >= 2, let time = Double(comps[1]) else {
                    print("SERVE_ERROR 0 invalid time command")
                    fflush(stdout)
                    continue
                }
                let seq = comps.count >= 3 ? comps[2] : "0"
                let fast = comps.count >= 4 && comps[3] == "fast"
                do {
                    try updateAtlasTexture(
                        time: time,
                        config: localConfig,
                        params: live
                    )
                    live.diskFlowTime = Float(time)
                    applyTraceProfile(fast: fast)
                    renderAndSignal(
                        seq,
                        fast: fast,
                        preferCachedTransport: true,
                        forceFullRetrace: comps[0] == "time-retrace"
                    )
                } catch {
                    print("SERVE_ERROR \(seq) atlas \(error)")
                    fflush(stdout)
                }
                continue
            }

            // "reconfig <argv-file> [seq] [fast]": re-resolve the render config from
            // a new argument list (the GUI emits it for camera/eye interpreter
            // edits), reuse the warm runtime, and re-render the last view. No
            // relaunch, no re-warm. The trace re-runs but the disk atlas / pipelines
            // are reused. With the "fast" mode the re-render keeps the last pose but
            // uses the argv's own (low, drag-grade) resolution and the fast trace
            // profile — the GUI immediately ladder-refines afterwards, so the edit
            // shows up in ~0.1 s instead of a full-res re-render.
            if trimmed.hasPrefix("reconfig ") {
                let comps = trimmed.split(separator: " ").map(String.init)
                let seq = comps.count >= 3 ? comps[2] : "0"
                let fastReconfig = comps.count >= 4 && comps[3] == "fast"
                do {
                    let path = comps.count >= 2 ? comps[1] : ""
                    let argv = try String(contentsOfFile: path, encoding: .utf8)
                        .split(separator: "\n").map(String.init).filter { !$0.isEmpty }
                    guard !argv.isEmpty else {
                        throw NSError(domain: "Blackhole", code: 140, userInfo: [NSLocalizedDescriptionKey: "empty reconfig argv"])
                    }
                    let rebuilt = ParamsBuilder.build(from: CLI.parse(arguments: argv))
                    guard var cfg2 = rebuilt.resolvedConfig, let p2 = rebuilt.packedParams else {
                        throw NSError(domain: "Blackhole", code: 141, userInfo: [NSLocalizedDescriptionKey: "reconfig produced no render config"])
                    }
                    try RenderSetup.validateWarmRuntimeSpecialization(
                        config: cfg2,
                        params: p2,
                        runtime: runtime
                    )
                    cfg2.serveFullFrameCompose = true
                    cfg2.diskAtlasData.removeAll(keepingCapacity: false)
                    cfg2.diskVolume0Data.removeAll(keepingCapacity: false)
                    cfg2.diskVolume1Data.removeAll(keepingCapacity: false)
                    if !cfg2.diskAtlasStackFrames.isEmpty {
                        try updateAtlasTexture(
                            time: Double(p2.diskFlowTime),
                            config: cfg2,
                            params: p2
                        )
                    }
                    localConfig = cfg2
                    live = p2
                    invalidateMRITransportCache()
                    // The rebuilt params carry the argv's full-quality integrator
                    // settings; refresh the profile base before re-applying a mode.
                    fullTraceH = p2.h
                    fullTraceMaxSteps = p2.maxSteps
                    if let c = lastCam {
                        let w = fastReconfig ? cfg2.width : c.w
                        let h = fastReconfig ? cfg2.height : c.h
                        applyView(camX: c.cx, camY: c.cy, camZ: c.cz, fovDeg: c.fov, rollDeg: c.roll,
                                  width: w, height: h, params: &live, config: &localConfig, rsD: rsD)
                    }
                    applyTraceProfile(fast: fastReconfig)
                    // The frame context bakes compose settings into Metal buffers at
                    // creation (e.g. exposure/look in the direct-linear ComposeParams),
                    // so a reconfig MUST rebuild it — otherwise interpreter edits are
                    // silently ignored on direct-linear sources. Rebuild costs ~ms and
                    // reconfigs are rare (one per slider settle).
                    frameContext?.close()
                    frameContext = nil
                    renderAndSignal(seq, fast: fastReconfig)
                } catch {
                    print("SERVE_ERROR \(seq) reconfig \(error)")
                    fflush(stdout)
                }
                continue
            }

            let parts = trimmed.split(separator: " ").map(String.init)
            guard parts.count >= 7,
                  let cx = Double(parts[0]), let cy = Double(parts[1]), let cz = Double(parts[2]),
                  let fov = Double(parts[3]), let roll = Double(parts[4]),
                  let w = Int(parts[5]), let h = Int(parts[6]) else {
                print("SERVE_ERROR bad-request")
                fflush(stdout)
                continue
            }
            let seq = parts.count >= 8 ? parts[7] : "0"
            let fast = parts.count >= 9 && parts[8] == "fast"
            lastCam = (cx, cy, cz, fov, roll, w, h)
            invalidateMRITransportCache()
            applyView(camX: cx, camY: cy, camZ: cz, fovDeg: fov, rollDeg: roll,
                      width: w, height: h, params: &live, config: &localConfig, rsD: rsD)
            applyTraceProfile(fast: fast)
            renderAndSignal(seq, fast: fast)
        }
    }

    /// Recompute the camera basis exactly as ParamsBuilder does (plus resolution)
    /// and write it into the live params/config; everything else stays fixed.
    private static func applyView(camX: Double, camY: Double, camZ: Double,
                                  fovDeg: Double, rollDeg: Double,
                                  width: Int, height: Int,
                                  params: inout PackedParams, config: inout ResolvedRenderConfig,
                                  rsD: Double) {
        let w = max(16, width)
        let h = max(16, height)
        let camPos = SIMD3<Float>(Float(rsD * camX), Float(rsD * camY), Float(rsD * camZ))
        let z = normalize(camPos)
        let vup = abs(z.z) > 0.999 ? SIMD3<Float>(0, 1, 0) : SIMD3<Float>(0, 0, 1)
        let planeX0 = normalize(cross(vup, z))
        let planeY0 = normalize(cross(z, planeX0))
        let roll = Float(rollDeg * Double.pi / 180.0)
        let planeX = cos(roll) * planeX0 + sin(roll) * planeY0
        let planeY = normalize(cross(z, planeX))
        let d = Float(Double(w) / (2.0 * tan(fovDeg * Double.pi / 360.0)))
        params.camPos = camPos
        params.planeX = planeX
        params.planeY = planeY
        params.z = z
        params.d = d
        params.width = UInt32(w)
        params.height = UInt32(h)
        params.fullWidth = UInt32(w)
        params.fullHeight = UInt32(h)
        params.offsetX = 0
        params.offsetY = 0
        config.width = w
        config.height = h
        let observer = ObserverStateFactory.build(
            metricName: config.metricName,
            spin: config.spinArg,
            massKg: config.M,
            rsMeters: rsD,
            camPosMeters: camPos,
            rollDegrees: rollDeg
        )
        config.observerFrameRequested = observer.requestedName
        config.observerFrameResolved = observer.resolvedName
        config.observerBoostBase = observer.boostBaseName
        config.observerBetaR = observer.betaR
        config.observerBetaTheta = observer.betaTheta
        config.observerBetaPhi = observer.betaPhi
        config.observerOrbitStability = observer.stability
        config.observerStateV1 = observer.state
    }
}
